#!/usr/bin/env node
import { homedir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
await import(pathToFileURL(join(homedir(), ".antigravity-agi", "tools", "antigravity-computer-use-mcp", "server.mjs")).href);
