#!/usr/bin/env node
// Temporary Wave-4 strangler exec shim (remove after Desktop restart).
import { pathToFileURL } from "node:url";
await import(pathToFileURL('~/.antigravity-agi/data/tools/antigravity-computer-use-mcp/server.mjs').href);
