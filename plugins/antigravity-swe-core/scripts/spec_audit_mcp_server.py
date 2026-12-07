#!/usr/bin/env python3
# Temporary Wave-4 strangler exec shim (remove after Desktop restart).
import os, sys
os.execv(sys.executable, [sys.executable, '~/.antigravity-agi/data/tools/spec-audit-mcp/spec_audit_mcp_server.py', *sys.argv[1:]])
