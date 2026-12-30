# Phase 1 run, 2026-12-30

Project ID and number are removed. Services were destroyed afterwards.

## Services while deployed
```
NAME            READY  MEMORY  MAX
turbine-mcp     True   1Gi     1
turbine-vision  True   1Gi     1
```

## scripts/smoke_deployment.py against the public addresses
```
PASS  vision, no token: HTTP 401
PASS  vision, expired token: HTTP 401
PASS  vision, token for another service: HTTP 401
PASS  vision, token without the scope: HTTP 403
PASS  mcp, no token: HTTP 401
PASS  mcp, expired token: HTTP 401
PASS  mcp, token for another service: HTTP 401
PASS  vision, valid token: image 1: ['craze'] from gemini-3.8-flash
PASS  mcp, token without the scope: refused (search_documents returned an error)
PASS  mcp, valid token: 3 passages
trace_id a1d73ac016b44e6db78a126cd61715e8
```

## One workflow run from a laptop, using both deployed services
Status approved, approver taken from the token (demo-planner), procedure MOCK-NW3000-LE-REPAIR-1.0 with 6 steps, 4 model calls, estimated USD 0.025 (excludes vision and embeddings).

## Cloud Run logs for that run's trace ID
```
turbine-vision {"at": "2026-12-30T02:52:39.906+00:00", "event": "llm_call", "status": "ok", "model": "gemini-3.8-flash", "ms": 5754, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
turbine-vision {"at": "2026-12-30T02:52:39.906+00:00", "event": "inspection", "status": "ok", "findings": 2, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
turbine-mcp {"at": "2026-12-30T02:52:40+00:00", "tool": "search_documents", "client": "demo-planner", "outcome": "ok", "ms": 11, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
turbine-mcp {"at": "2026-12-30T02:52:40+00:00", "tool": "search_documents", "client": "demo-planner", "outcome": "ok", "ms": 3, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
turbine-mcp {"at": "2026-12-30T02:52:40+00:00", "tool": "search_documents", "client": "demo-planner", "outcome": "ok", "ms": 3, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
turbine-mcp {"at": "2026-12-30T02:52:40+00:00", "tool": "search_documents", "client": "demo-planner", "outcome": "ok", "ms": 229, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
turbine-mcp {"at": "2026-12-30T02:52:41+00:00", "tool": "search_documents", "client": "demo-planner", "outcome": "ok", "ms": 3, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
turbine-mcp {"at": "2026-12-30T02:52:41+00:00", "tool": "search_documents", "client": "demo-planner", "outcome": "ok", "ms": 239, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
turbine-mcp {"at": "2026-12-30T02:52:41+00:00", "tool": "search_work_orders", "client": "demo-planner", "outcome": "ok", "ms": 1, "trace_id": "6d54fa22f49f45d1bfa585e8a08cb5b2"}
```

## Second run, for console screenshots (2026-12-30)

The same two services were redeployed from commit bf59810, passed all ten checks again, and were destroyed afterwards. The console header is cropped off both images.

![Cloud Run services](console-cloud-run.png)

![One trace ID in both services' logs](console-logs-trace.png)

Trace ID 7694ef1ae07f4ad387269d34f0128bac.
