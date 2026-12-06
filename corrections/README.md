# Existing Naver post correction workflow

- Run: Actions → Existing Naver post correction (review only) → Run workflow → batch 20261206.
- Pushes changing the workflow or correction code also run a review-only check.
- Source SHA pinned, exact known existing IDs/URLs/topic keys, no new publishing, no deletion, no credentials, no AI API calls. Uses the standard Ubuntu runner in this public repository and free local Pillow rendering.
- Downloads corrected JSON, TXT, HTML, five PNGs, integrity report, and receipt template for each existing post. PNGs preserve dimensions, order, palette, footer placement, not pixel-identical original artwork. Check the artifact visually before replacing images.
- **Not a Naver editor connector.** Naver discontinued its blog writing API on 2020-05-06: https://developers.naver.com/notice/article/7527. No supported authenticated update endpoint has been established. Do not use hidden APIs or login workarounds. Apply through the official editor in the existing post (not a new post), then verify the original URL, corrected text/PNG, links, PC/mobile views, and update the life_blog index with the actual result. Receipt template is not proof of editing.
- To add another correction, register a reviewed immutable commit and exact existing post identities in a new corrections/YYYYMMDD.json. The existing post's identity must be established independently before registration. Do not merge correction drafts into the automatic publication queue. The workflow only checks source references and file structure; official claims and current conditions require a human/AI source recheck.

## 공식 편집기 정정 보조 (2026-12-07)

압축 해제 후 `정정작업.html`을 열면 기존 글번호별 `edit-assist.html`로 연결됩니다. 기존 글 열기, 문단별 복사, PNG 위치 확인, 수동 검수 체크를 제공합니다. 네이버 로그인·수정·저장은 운영자가 공식 편집기에서 직접 수행합니다. 체크박스는 확인 보조일 뿐 실제 게시글 검증 또는 GitHub 상태 변경이 아닙니다. 네이버 사전 허락 없는 자동 게재는 제한될 수 있습니다: https://help.naver.com/service/19212/contents/14953?lang=ko . 공식 허가·지원되는 수정 인터페이스가 확인되지 않아 무인 편집 기능은 구현하지 않습니다.
