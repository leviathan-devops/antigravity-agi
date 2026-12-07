#!/usr/bin/env python3
# Temporary Wave-4 strangler exec shim (remove after Desktop restart).
import os, sys
os.execv(sys.executable, [sys.executable, '~/.gemini/config/plugins/tencentdb-memory/scripts/tencentdb_memory_mcp_server.py', *sys.argv[1:]])
