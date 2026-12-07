#!/usr/bin/env node
// Temporary Wave-4 strangler exec shim (remove after Desktop restart).
import { pathToFileURL } from "node:url";
await import(pathToFileURL('~/.gemini/config/plugins/example-dashboard/mcp/example_app_browser_mcp.mjs').href);
