#!/usr/bin/env python3
import os, sys
os.execv(sys.executable, [sys.executable, os.path.expanduser('~/.gemini/config/plugins/ars-umbris-studio/mcp/arsumbris_mcp_server.py'), *sys.argv[1:]])
