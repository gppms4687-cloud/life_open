"""Offline, existing-post-only correction bundle builder. No Naver write or AI API."""
import argparse
import hashlib
import html
import json
import re
import subprocess
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = ROOT / "corrections"
BLOG = "moneyfactnote"
SIZE = (1080, 720)
NAVY, ORANGE, PALE = "#183153", "#e67e22", "#eef3fa"
POST = re.compile(r"[0-9]{10,15}\Z")
SLOT = re.compile(r"20[0-9]{6}-[0-9]{4}\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")
BATCH = re.compile(r"20[0-9]{6}\Z")

def need(ok, message):
    if not ok:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])

def load(data):
    return json.loads(data)

def jsonbytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()

def post_url(post_id):
    need(isinstance(post_id, str) and POST.fullmatch(post_id), "invalid existing post ID")
    return f"https://blog.naver.com/{BLOG}/{post_id}"

def validate_manifest(m):
    need(m["version"] == 1 and m["blog_id"] == BLOG, "wrong manifest")
    need(m["mode"] == "existing-post-correction-only", "new publishing forbidden")
    need(SHA.fullmatch(m["source_commit"]), "immutable source commit required")
    seen_ids, seen_keys, seen_slots = set(), set(), set()
    need(isinstance(m["posts"], list) and m["posts"], "no targets")
    for p in m["posts"]:
        need(SLOT.fullmatch(p["slot"]), "invalid slot")
        need(p["url"] == post_url(p["post_id"]), "URL/ID mismatch")
        need(SHA.fullmatch(p["draft_blob"]), "unbound draft")
        need(p["post_id"] not in seen_ids and p["topic_key"] not in seen_keys and p["slot"] not in seen_slots, "duplicate correction target")
        seen_ids.add(p["post_id"]); seen_keys.add(p["topic_key"]); seen_slots.add(p["slot"])
    return m

def is_official(url):
    u = urlsplit(url)
    host = u.hostname or ""
    return (u.scheme == "https" and not u.username and not u.password and
            (host == "go.kr" or host.endswith(".go.kr") or
             host == "korea.kr" or host.endswith(".korea.kr") or
             host == "kinfa.or.kr" or host.endswith(".kinfa.or.kr") or
             host == "law.go.kr" or host.endswith(".law.go.kr") or
             host in {"www.nps.or.kr","www.nhis.or.kr","www.fss.or.kr","www.bok.or.kr"}))

def body_count(d):
    pieces = d["summary"] + d["intro"] + [p for s in d["sections"] for p in s["paragraphs"]] + [p for f in d["faq"] for p in (f["question"],f["answer"])] + d["closing"]
    return sum(not c.isspace() for c in unicodedata.normalize("NFC", "".join(pieces)))

def validate_draft(p, d, imagecopy):
    for field in ("title", "topic_key", "category_hint", "publish_at"):
        need(d[field] == p[field], f"identity changed: {field}")
    need(d["status"] == "draft", "unexpected draft status")
    need(len(d["summary"]) == len(d["summary_highlights"]) == 3, "three summary bullets required")
    need(len(d["sections"]) == 4 and len(d["faq"]) == 3, "four sections and three Q&A required")
    need(1800 <= body_count(d) <= 2500, "body length outside contract")
    need(imagecopy["review_only"] is True and imagecopy["topic_key"] == p["topic_key"], "image identity mismatch")
    images = imagecopy["images"]
    need([x["file"] for x in images] == [f"{i:02}.png" for i in range(1,6)], "image numbering mismatch")
    need(len(d["sources"]) >= 1, "missing official sources")
    sources = {x["id"]: x for x in d["sources"]}
    need(len(sources) == len(d["sources"]), "duplicate source ID")
    for s in sources.values():
        need(is_official(s["url"]) and s["agency"] and s["evidence"], "invalid source reference")
    for item in d["sections"] + d["faq"] + [d["table"]] + images:
        need(item["source_ids"] and set(item["source_ids"]) <= sources.keys(), "unbound source ID")
    need(all(len(r) == len(d["table"]["headers"]) for r in d["table"]["rows"]), "table width mismatch")
    for section, im in zip(d["sections"], images[1:]):
        need(section["heading"] == im["heading"] and section["visual"]["items"] == im["lines"], "section/image text mismatch")
    for im in images:
        need(1 <= len(im["lines"]) <= 5 and all(isinstance(x,str) and x.strip() for x in im["lines"]), "invalid card text")
    return sources

def read_blob(commit, path):
    return git("show", f"{commit}:{path}")

def render_card(path, card, sources, brand="생활경제록"):
    from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
    fontfile = Path("/usr/share/fonts/truetype/nanum/NanumGothic.ttf")
    boldfile = fontfile.with_name("NanumGothicBold.ttf")
    need(fontfile.is_file() and boldfile.is_file(), "Korean fonts missing")
    im = Image.new("RGB", SIZE, "#eef3f6")
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((28,28,1052,692),radius=32,fill="white",outline="#d6e2ea",width=2)
    draw.rounded_rectangle((64,74,145,83),radius=4,fill=ORANGE)

    def fit(value, box, top_size, minimum, color, bold=False):
        x,y,r,b = box
        for size in range(top_size,minimum-1,-1):
            font = ImageFont.truetype(str(boldfile if bold else fontfile),size)
            lines = []
            for word in value.split():
                if draw.textlength(word,font=font) > r-x-8:
                    break
                if not lines or draw.textlength(lines[-1]+" "+word,font=font) > r-x-8:
                    lines.append(word)
                else:
                    lines[-1] += " "+word
            else:
                step=size+8
                start=y+(b-y-step*len(lines))//2
                if start<y: continue
                positions=[(x+4,start+i*step) for i in range(len(lines))]
                if all(x <= draw.textbbox(pos,t,font=font,anchor="lt")[0] and
                       draw.textbbox(pos,t,font=font,anchor="lt")[2] <= r and
                       y <= draw.textbbox(pos,t,font=font,anchor="lt")[1] and
                       draw.textbbox(pos,t,font=font,anchor="lt")[3] <= b
                       for pos,t in zip(positions,lines)):
                    for pos,t in zip(positions,lines):
                        draw.text(pos,t,font=font,fill=color,anchor="lt")
                    return
        raise ValueError(f"card text would overflow: {value}")

    cover = card["file"] == "01.png"
    if cover:
        draw.rounded_rectangle((64,108,1016,594),radius=28,fill=NAVY)
        fit(card["heading"],(100,126,980,268),56,32,"white",True)
        first,last=276,570
    else:
        fit(card["heading"],(64,102,1016,213),47,30,NAVY,True)
        first,last=229,596
    row=(last-first)//len(card["lines"])
    for i,t in enumerate(card["lines"]):
        y=first+i*row
        draw.rounded_rectangle((82,y+3,998,y+row-5),radius=14,fill=PALE)
        draw.ellipse((100,y+row//2-7,114,y+row//2+7),fill=ORANGE)
        fit(t,(128,y+5,978,y+row-7),36,23,NAVY)
    draw.line((64,610,1016,610),fill="#dce8ee",width=2)
    fit(brand,(64,619,260,672),27,21,NAVY,True)
    labels=[sources[s]["agency"]+" "+(sources[s]["published"] or "게시일 미표시") for s in card["source_ids"]]
    footer="출처 "+labels[0]+(f" 외 {len(labels)-1}건 (본문 참조)" if len(labels)>1 else "")
    fit(footer,(274,614,1016,676),23,18,NAVY)
    meta=PngImagePlugin.PngInfo()
    meta.add_itxt("CorrectionCopy",json.dumps(card,ensure_ascii=False,sort_keys=True))
    meta.add_itxt("Sources",json.dumps(labels,ensure_ascii=False))
    im.save(path,pnginfo=meta,optimize=True)
    with Image.open(path) as checked:
        checked.load()
        need(checked.size == SIZE and load(checked.info["CorrectionCopy"]) == card,"PNG verification failed")

def clean_preview(raw):
    text=raw.decode("utf-8")
    text=re.sub(r'<figcaption class="image-copy-note">.*?</figcaption>',"",text,flags=re.S)
    text=re.sub(r'<div class="notice">.*?</div>',"",text,count=1,flags=re.S)
    need(len(re.findall(r'<img src="0[1-5]\.png"',text)) == 5, "preview image count")
    need('class="summary-box"' in text and '#bdfdfa' in text and '19px' in text, "preview format missing")
    return text.encode("utf-8")


def editor_assist(p, d, images):
    # Local-only HTML. No login, Naver DOM manipulation, or network requests.
    # Every copy/open action is explicitly initiated by the operator.
    e = lambda s: html.escape(str(s), quote=True)
    def copy_block(label, value):
        return ('<div class="copy"><b>'+e(label)+'</b><textarea readonly rows="4">'+
                e(value)+'</textarea><button type="button" class="copy-btn">문구 복사</button></div>')
    def picture(i):
        im=images[i-1]
        name=im["file"]
        return '<figure><a href="'+e(name)+'" target="_blank" rel="noopener"><img src="'+e(name)+'" alt="'+e(im["heading"])+'"></a><figcaption>'+e(name)+' · 기존 이미지 위치에 직접 교체</figcaption></figure>'
    fragments=[picture(1),copy_block("3줄 요약","\n".join(d["summary"])),copy_block("도입","\n\n".join(d["intro"]))]
    for i,s in enumerate(d["sections"],2):
        fragments += ["<h2>"+e(s["heading"])+"</h2>",picture(i),copy_block("본문 "+str(i-1),"\n\n".join(s["paragraphs"]))]
    tab=d["table"]
    fragments += [copy_block("비교표 (탭으로 구분)","\n".join("\t".join(row) for row in [tab["headers"]]+tab["rows"])),
                  copy_block("FAQ","\n\n".join("Q. "+f["question"]+"\n→ "+f["answer"] for f in d["faq"])),
                  copy_block("마무리","\n\n".join(d["closing"])),
                  copy_block("공식 출처","\n\n".join(s["agency"]+" · "+s["title"]+"\n"+s["url"] for s in d["sources"]))]
    style="body{max-width:860px;margin:32px auto;padding:0 18px;font:16px/1.65 system-ui,sans-serif;color:#183153}textarea{display:block;width:100%;box-sizing:border-box;margin:8px 0;padding:12px;font:inherit;color:#222}button{padding:8px 16px;cursor:pointer}img{width:100%;max-width:540px;height:auto}figure{margin:18px 0}figcaption{font-size:14px}section{border:1px solid #cbd5e1;padding:16px;margin:20px 0}.copy{margin:20px 0}a{color:#17478c}h2{margin-top:36px}"
    js="""document.querySelectorAll('.copy-btn').forEach(button=>button.addEventListener('click',async()=>{const area=button.parentElement.querySelector('textarea');area.focus();area.select();let ok=false;try{if(navigator.clipboard){await navigator.clipboard.writeText(area.value);ok=true;}}catch(e){}if(!ok){try{ok=document.execCommand('copy')}catch(e){}}button.textContent=ok?'복사 완료':'선택됨 · Ctrl+C로 복사';}));"""
    checks=["기존 글 번호와 제목 일치 확인","공식 원문 최신성·조건 재확인","기존 글의 수정 메뉴 사용 (신규 작성·삭제·예약 금지)","본문·PNG 5장·표·출처 링크 대조","요약과 본문 19, 출처 포스트잇, PC/모바일 편집 확인","수정 저장 후 기존 URL의 공개 글 재검수"]
    return ('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>기존 글 정정 보조</title><style>'+style+'</style><body>'
            '<h1>기존 글 정정 보조</h1><p>'+e(p["title"])+'</p><p>글번호: '+e(p["post_id"])+'</p>'
            '<section><p>네이버 로그인은 본인 브라우저에서만 진행하세요. 아래 링크는 기존 공개 글을 열 뿐이며 자동 저장하지 않습니다.</p>'
            '<p><a target="_blank" rel="noopener noreferrer" href="'+e(p["url"])+'">기존 공개 글 열기 → 수정 메뉴 선택</a></p>'
            '<p><a href="preview.html" target="_blank" rel="noopener">정정 미리보기</a> · <a href="본문.txt">본문 TXT</a> · <a href="receipt.template.json">수정 확인 기록 양식</a></p></section>'
            +''.join(fragments)+'<h2>실제 수정 확인</h2><p>체크는 운영자 확인용이며 자동으로 공개 글을 검증하거나 GitHub 기록을 변경하지 않습니다.</p>'
            +''.join('<p><label><input type="checkbox"> '+e(x)+'</label></p>' for x in checks)
            +'<script>'+js+'</script></body></html>')

def build(batch, output):
    need(BATCH.fullmatch(batch), "invalid batch")
    m=validate_manifest(load((MANIFESTS / (batch+".json")).read_bytes()))
    sha=m["source_commit"]
    need(git("rev-parse",sha).decode().strip()==sha, "source commit not checked out/fetched")
    output.mkdir(parents=True,exist_ok=False)
    report={"batch":batch,"source_commit":sha,"status":"awaiting_existing_post_editor","new_publish_allowed":False,"naver_write_attempted":False,"paid_generation_used":False,"official_sources_live_rechecked":False,"posts":[]}
    for p in m["posts"]:
        prefix="drafts/"+p["slot"]+"/"
        raw=read_blob(sha,prefix+"draft.json")
        need(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==p["draft_blob"],"draft blob mismatch")
        d=load(raw)
        iraw=read_blob(sha,prefix+"image-copy.corrected.json")
        imagecopy=load(iraw)
        sources=validate_draft(p,d,imagecopy)
        dest=output/p["post_id"]
        dest.mkdir()
        (dest/"draft.json").write_bytes(raw)
        (dest/"image-copy.corrected.json").write_bytes(iraw)
        (dest/"본문.txt").write_bytes(read_blob(sha,prefix+"본문.txt"))
        (dest/"태그.txt").write_text(", ".join(d["tags"]),encoding="utf-8")
        (dest/"preview.html").write_bytes(clean_preview(read_blob(sha,prefix+"preview.html")))
        for card in imagecopy["images"]:
            render_card(dest/card["file"],card,sources)
        (dest/"edit-assist.html").write_text(editor_assist(p,d,imagecopy["images"]),encoding="utf-8")
        hashes={f.name:digest(f.read_bytes()) for f in sorted(dest.iterdir())}
        receipt={"post_id":p["post_id"],"url":p["url"],"topic_key":p["topic_key"],"source_commit":sha,"files_sha256":hashes,"status":"awaiting_editor","checks":{"existing_post_url_unchanged":False,"official_sources_rechecked":False,"pc_and_mobile_reviewed":False,"published_body_and_images_verified":False}}
        (dest/"receipt.template.json").write_bytes(jsonbytes(receipt))
        report["posts"].append({**p,"body_chars":body_count(d),"files_sha256":hashes,"status":"awaiting_editor"})
    (output/"report.json").write_bytes(jsonbytes(report))
    (output/"README.md").write_text(
        "# 기존 글 정정 전용\n\n신규 작성·예약·삭제·재게시 금지. 아래 기존 주소의 수정 메뉴만 사용.\n"
        "PNG는 기존 팔레트·1080×720·번호·출처 위치를 따르는 무료 로컬 렌더링 교체 시안입니다. 원래 그림을 픽셀 단위로 유지한 것은 아닙니다.\n"
        "실제 네이버 수정 전 공식 원문 최신성, 이미지 글자 잘림, 본문·이미지·PC/모바일 및 네이버 포스트잇을 확인해야 합니다. "
        "이 실행은 공개 페이지나 네이버 계정에 접속하지 않았으며 수정 완료가 아닙니다.\n\n"+
        "\n".join(f"- [{p['title']}]({p['url']}) — 폴더 {p['post_id']}" for p in report["posts"])+"\n",encoding="utf-8")
    links="".join('<li><a href="'+p["post_id"]+'/edit-assist.html">'+html.escape(p["title"])+'</a> · '+p["post_id"]+'</li>' for p in report["posts"])
    (output/"정정작업.html").write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>기존 글 정정 작업</title><body><h1>기존 글 정정 작업</h1><p>압축 해제 후 이 파일을 여세요. 각 글의 실제 수정·저장은 공식 편집기에서 직접 진행합니다.</p><ol>'+links+'</ol></body></html>',encoding="utf-8")
    return report

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--batch",required=True)
    ap.add_argument("--output",required=True,type=Path)
    args=ap.parse_args()
    print(json.dumps(build(args.batch,args.output),ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
