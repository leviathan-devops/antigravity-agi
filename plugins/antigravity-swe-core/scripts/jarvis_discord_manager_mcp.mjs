#!/usr/bin/env node
// Temporary Wave-4 strangler exec shim (remove after Desktop restart).
import { pathToFileURL } from "node:url";
await import(pathToFileURL('~/.antigravity-agi/data/managers/jarvis-discord-manager/mcp/server.mjs').href);
