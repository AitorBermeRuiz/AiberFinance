# Capture, through the API only

Code: the service's `capture/capture.py`, `capture/notice_reader.py`, `shared/trimming.py`, `ai/port.py`, `ai/providers/` and `store/advance_notices.py`.

`POST /api/capture/notices` with the header `X-Api-Token: dev-token` and `{"source": "openbank" | "caixabank", "raw_text": "…"}`; the shapes are in `web/e2e/service.ts` and the README. A card purchase becomes a pending row whose proposal comes from a rule, memory («La última vez en …»), the AI («La IA lo pone en …») or Otros. A notice that is no movement answers `ignored`; the same notice twice is kept once. Advance notices: `service/tests/test_capturing_an_advance_notice.py`.
