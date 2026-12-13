(function () {
  if (window.main) return;

  const TOKEN = window.__AU_TOKEN__ || new URLSearchParams(location.search).get('token') || '';
  const CLIENT_ID = (typeof crypto !== 'undefined' && crypto.randomUUID)
    ? crypto.randomUUID()
    : ('au-' + Math.random().toString(36).slice(2) + Date.now().toString(36));

  function withToken(path) {
    if (!TOKEN) return path;
    try {
      const u = new URL(path, location.origin);
      if (u.origin === location.origin && !u.searchParams.has('token')) {
        u.searchParams.set('token', TOKEN);
      }
      return u.pathname + u.search + u.hash;
    } catch {
      return path;
    }
  }

  function withTokenAbs(path) {
    return location.origin + withToken(path);
  }

  // Patch fetch so same-origin requests from au-host or projections always forward gateway token
  const origFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    try {
      const rawUrl = typeof input === 'string' ? input : (input && input.url) || '';
      const u = new URL(rawUrl, location.origin);
      if (u.origin === location.origin && TOKEN) {
        if (!u.searchParams.has('token')) u.searchParams.set('token', TOKEN);
        const nextInit = Object.assign({}, init || {});
        const headers = new Headers(nextInit.headers || (typeof input !== 'string' && input && input.headers) || {});
        if (!headers.has('Authorization')) headers.set('Authorization', 'Bearer ' + TOKEN);
        nextInit.headers = headers;
        return origFetch(u.toString(), nextInit);
      }
    } catch {}
    return origFetch(input, init);
  };

  async function rpc(method, ...args) {
    const res = await origFetch(withToken('/_au/rpc'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Au-Client-Id': CLIENT_ID,
        ...(TOKEN ? { Authorization: 'Bearer ' + TOKEN } : {}),
      },
      body: JSON.stringify({ method, args }),
    });
    const text = await res.text();
    let parsed;
    try {
      parsed = JSON.parse(text);
    } catch {
      throw new Error('au-host rpc invalid json (' + res.status + '): ' + text.slice(0, 120));
    }
    if (!res.ok || parsed.error) {
      throw new Error(parsed.error || ('RPC failed: ' + method + ' (' + res.status + ')'));
    }
    return parsed.result;
  }

  function rpcSync(method, ...args) {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', withToken('/_au/rpc'), false);
    xhr.setRequestHeader('Content-Type', 'application/json');
    xhr.setRequestHeader('X-Au-Client-Id', CLIENT_ID);
    if (TOKEN) xhr.setRequestHeader('Authorization', 'Bearer ' + TOKEN);
    xhr.send(JSON.stringify({ method, args }));
    if (xhr.status >= 200 && xhr.status < 300) {
      try {
        const parsed = JSON.parse(xhr.responseText);
        if (!parsed.error) return parsed.result;
      } catch {}
    }
    return {};
  }

  function sendFireAndForget(method, ...args) {
    void rpc(method, ...args).catch(() => {});
  }

  // Event bus backed by Server-Sent Events
  const listeners = new Map();
  function onEvent(channel, fn) {
    let set = listeners.get(channel);
    if (!set) {
      set = new Set();
      listeners.set(channel, set);
    }
    set.add(fn);
    return () => {
      set.delete(fn);
    };
  }

  function dispatchEvent(channel, payload) {
    const set = listeners.get(channel);
    if (!set) return;
    for (const fn of Array.from(set)) {
      try {
        fn(payload);
      } catch (err) {
        console.error('[au-host shim event error]', channel, err);
      }
    }
  }

  // Visibility-gated + BroadcastChannel-deduped SSE to prevent exhausting Electron's
  // 6-sockets-per-host SimpleURLLoaderWrapper pool across hidden/background sidecar iframes.
  let es = null;
  let sseReconnectTimer = null;
  const sseBus = (typeof BroadcastChannel !== 'undefined') ? new BroadcastChannel('au-host-sse-bus-v1') : null;
  const LEADER_KEY = 'au-host-sse-leader-v1';
  const LEADER_TTL_MS = 6000;
  let leaderHeartbeat = null;

  function closeEvents() {
    if (sseReconnectTimer) { clearTimeout(sseReconnectTimer); sseReconnectTimer = null; }
    if (leaderHeartbeat) { clearInterval(leaderHeartbeat); leaderHeartbeat = null; }
    if (es) {
      try { es.close(); } catch {}
      es = null;
    }
    try {
      const cur = JSON.parse(localStorage.getItem(LEADER_KEY) || 'null');
      if (cur && cur.id === CLIENT_ID) localStorage.removeItem(LEADER_KEY);
    } catch {}
  }

  function tryClaimLeader() {
    if (document.visibilityState !== 'visible') return false;
    try {
      const now = Date.now();
      const cur = JSON.parse(localStorage.getItem(LEADER_KEY) || 'null');
      if (cur && cur.id !== CLIENT_ID && (now - cur.ts) < LEADER_TTL_MS) {
        return false;
      }
      localStorage.setItem(LEADER_KEY, JSON.stringify({ id: CLIENT_ID, ts: now }));
      return true;
    } catch {
      return true;
    }
  }

  if (sseBus) {
    sseBus.onmessage = (ev) => {
      const msg = ev && ev.data;
      if (msg && msg.from !== CLIENT_ID && msg.channel) {
        dispatchEvent(msg.channel, msg.payload);
      }
    };
  }

  function connectEvents() {
    if (document.visibilityState !== 'visible') {
      closeEvents();
      return;
    }
    if (!tryClaimLeader()) {
      if (es) { try { es.close(); } catch {} es = null; }
      return;
    }
    if (es) return;
    const url = withToken('/_au/events?clientId=' + encodeURIComponent(CLIENT_ID));
    es = new EventSource(url);
    leaderHeartbeat = setInterval(() => {
      if (document.visibilityState !== 'visible') { closeEvents(); return; }
      try { localStorage.setItem(LEADER_KEY, JSON.stringify({ id: CLIENT_ID, ts: Date.now() })); } catch {}
    }, 2500);
    es.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg && msg.channel) {
          dispatchEvent(msg.channel, msg.payload);
          if (sseBus) sseBus.postMessage({ from: CLIENT_ID, channel: msg.channel, payload: msg.payload });
        }
      } catch {}
    };
    es.onerror = () => {
      if (document.visibilityState !== 'visible') {
        closeEvents();
        return;
      }
      if (es) { try { es.close(); } catch {} es = null; }
      if (!sseReconnectTimer) {
        sseReconnectTimer = setTimeout(() => { sseReconnectTimer = null; connectEvents(); }, 4000);
      }
    };
  }

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') connectEvents();
    else closeEvents();
  });
  window.addEventListener('pagehide', closeEvents);
  window.addEventListener('beforeunload', closeEvents);
  setInterval(() => {
    if (document.visibilityState === 'visible' && !es) connectEvents();
  }, 4000);
  connectEvents();

  let nextSubscriptionToken = 1;
  let zoomFactor = 1;

  const api = {
    platform: 'linux',
    getZoomFactor: () => zoomFactor,
    setZoomFactor: (factor) => { zoomFactor = Number(factor) || 1; },

    daemon: {
      status: (config) => rpc('daemon:status', config),
      start: (config) => rpc('daemon:start', config),
      stop: (config) => rpc('daemon:stop', config),
      onLog: (listener) => onEvent('daemon:log', (line) => listener(line)),
      onExit: (listener) => onEvent('daemon:exit', (p) => listener(p.code, p.entryPath)),
    },

    app: {
      initialEntry: () => {
        const fromUrl = new URLSearchParams(location.search).get('entry');
        if (fromUrl) return Promise.resolve(fromUrl);
        return rpc('app:initial-entry');
      },
    },

    windows: {
      open: async (entry) => {
        const u = new URL(location.href);
        u.searchParams.set('entry', entry);
        if (TOKEN) u.searchParams.set('token', TOKEN);
        location.href = u.toString();
        return { focused: true };
      },
      newWorkspace: async () => {
        const u = new URL(location.href);
        u.searchParams.delete('entry');
        if (TOKEN) u.searchParams.set('token', TOKEN);
        location.href = u.toString();
      },
    },

    hostbridge: {
      start: (entry) => rpc('hostbridge:start', entry),
      stop: () => rpc('hostbridge:stop'),
      onCommand: (handler) => onEvent('hostbridge:command', (msg) => {
        void Promise.resolve(handler(msg.command)).then(
          (result) => sendFireAndForget('hostbridge:command-reply', { id: msg.id, result }),
          (err) => sendFireAndForget('hostbridge:command-reply', { id: msg.id, error: err && err.message ? err.message : String(err) }),
        );
      }),
    },

    mcp: {
      status: (workspace) => rpc('mcp:status', workspace),
      start: (workspace) => rpc('mcp:start', workspace),
      stop: (workspace) => rpc('mcp:stop', workspace),
      skillManifest: (workspace, adapter) => rpc('mcp:skill-manifest', workspace, adapter),
      injectManifest: (workspace, adapter) => rpc('mcp:inject-manifest', workspace, adapter),
      listAdapters: (workspace) => rpc('mcp:list-adapters', workspace),
      launch: (workspace, opts) => rpc('mcp:launch', workspace, opts),
      listDormant: (workspace) => rpc('mcp:list-dormant', workspace),
      retentionPreview: (workspace, windowMs) => rpc('mcp:retention-preview', workspace, windowMs),
      retentionConfig: (workspace) => rpc('mcp:retention-config', workspace),
      setRetentionWindow: (workspace, windowDays) => rpc('mcp:set-retention-window', workspace, windowDays),
      retireSession: (workspace, session) => rpc('mcp:retire-session', workspace, session),
      saveProfile: (workspace, name, data) => rpc('mcp:save-profile', workspace, name, data),
      listProfiles: (workspace) => rpc('mcp:list-profiles', workspace),
      deleteProfile: (workspace, name, filePath) => rpc('mcp:delete-profile', workspace, name, filePath),
      toolPaths: () => rpc('mcp:tool-paths'),
      saveToolPaths: (patch) => rpc('mcp:save-tool-paths', patch),
      pathExists: (p) => rpc('mcp:path-exists', p),
      openPathsFile: () => rpc('mcp:open-paths-file'),
      onLog: (listener) => onEvent('mcp:log', (line) => listener(line)),
      onExit: (listener) => onEvent('mcp:exit', (code) => listener(code)),
    },

    shell: {
      showItemInFolder: async (p) => { console.info('[au-host sidecar] showItemInFolder:', p); },
      openPath: async (p) => { console.info('[au-host sidecar] openPath:', p); return ''; },
      openExternal: async (url) => {
        if (/^https?:\/\//i.test(url)) window.open(url, '_blank', 'noopener');
      },
    },

    workspace: {
      addMember: (wsRoot, member) => rpc('workspace:add-member', wsRoot, member),
      removeMember: (wsRoot, name) => rpc('workspace:remove-member', wsRoot, name),
      setMemberRole: (wsRoot, name, role) => rpc('workspace:set-member-role', wsRoot, name, role),
      setMemberDisabled: (wsRoot, name, disabled) => rpc('workspace:set-member-disabled', wsRoot, name, disabled),
      declarePeer: (memberRoot, memberName, peerName, remote) => rpc('workspace:declare-peer', memberRoot, memberName, peerName, remote),
      scaffoldRegistry: (memberRoot, memberName, description) => rpc('workspace:scaffold-registry', memberRoot, memberName, description),
      pickFolder: async () => {
        try {
          const v = window.prompt('Enter Ars Umbris directory path:', '~/.antigravity-agi/data/knowledge-graphs/');
          return v && v.trim() ? v.trim() : null;
        } catch {
          return null;
        }
      },
    },

    recents: {
      listWorkspaces: () => rpc('recents:list-workspaces'),
      touchWorkspace: (ws) => rpc('recents:touch-workspace', ws),
      listCompositions: (root) => rpc('recents:list-compositions', root),
      touchComposition: (root, compositionPath) => rpc('recents:touch-composition', root, compositionPath),
    },

    viewState: {
      load: (comp) => rpcSync('viewstate:load', comp),
      loadNode: (comp, node) => rpcSync('viewstate:load-node', comp, node),
      set: (comp, node, sub, value) => sendFireAndForget('viewstate:set', comp, node, sub, value),
      prune: (comp, liveNodeIds) => sendFireAndForget('viewstate:prune', comp, liveNodeIds),
      drop: (comp) => sendFireAndForget('viewstate:drop', comp),
    },

    theme: {
      changed: (state) => sendFireAndForget('theme:changed', state),
      onApply: (cb) => onEvent('theme:apply', (state) => cb(state)),
    },

    engine: {
      read: (entryPath, request) => rpc('engine:read', entryPath, request),
      subscribe: (entryPath, request, onEv) => {
        const token = nextSubscriptionToken++;
        const off = onEvent('engine:subscription-event', (msg) => {
          if (msg && msg.token === token) onEv(msg.event);
        });
        void rpc('engine:subscribe', token, entryPath, request).catch((err) => {
          onEv({ kind: 'closed', error: err && err.message ? err.message : String(err), reason: 'transient' });
        });
        return () => {
          off();
          void rpc('engine:unsubscribe', token).catch(() => {});
        };
      },
      watchReady: (entryPath, onReady) => {
        const token = nextSubscriptionToken++;
        const off = onEvent('engine:ready-change', (msg) => {
          if (msg && msg.token === token) onReady(Boolean(msg.ready));
        });
        void rpc('engine:watch-ready', token, entryPath).then((res) => {
          if (res && typeof res.ready === 'boolean') onReady(res.ready);
        }).catch(() => {});
        return () => {
          off();
          void rpc('engine:unwatch-ready', token).catch(() => {});
        };
      },
      register: (entryPath, name, path, remote) => rpc('engine:register', entryPath, name, path, remote),
      deviceConfig: (entryPath) => rpc('engine:device-config', entryPath),
    },

    projections: {
      isDevelopment: () => rpc('projection:development'),
      resolveSource: async (key, directory, entry, fromDisk) => {
        const relBase = await rpc('projection:resolve-source', key, directory, entry, fromDisk);
        return location.origin + relBase;
      },
      watchBuild: (directory, enabled) => rpc('projection:watch-build', directory, enabled),
      onBuild: (listener) => onEvent('projection:build', (msg) => listener(msg)),
      registerSource: (key, directory) => rpc('projection:register-source', key, directory),
      unregisterSource: (key) => rpc('projection:unregister-source', key),
    },

    files: {
      read: (entryPath, filePath) => rpc('files:read', entryPath, filePath),
      write: (entryPath, filePath, content, expectedHash) => rpc('files:write', entryPath, filePath, content, expectedHash),
      exists: (entryPath, filePath) => rpc('files:exists', entryPath, filePath),
      delete: (entryPath, filePath, expectedHash) => rpc('files:delete', entryPath, filePath, expectedHash),
      rename: (entryPath, from, to) => rpc('files:rename', entryPath, from, to),
    },

    assets: {
      url: async (entryPath, fileRef) => {
        const rel = await rpc('assets:url', entryPath, fileRef);
        return rel ? withTokenAbs(rel) : null;
      },
    },

    scope: {
      setIgnores: (entryPath, root, patterns) => rpc('scope:setIgnores', entryPath, root, patterns),
    },

    dialog: {
      select: async () => {
        try {
          const v = window.prompt('Enter Ars Umbris workspace folder path:', '~/.antigravity-agi/data/knowledge-graphs/');
          return v && v.trim() ? v.trim() : null;
        } catch {
          return null;
        }
      },
      pickPath: async (kind) => {
        try {
          const v = window.prompt('Enter ' + kind + ' path:', '~/.antigravity-agi/data/knowledge-graphs/');
          return v && v.trim() ? v.trim() : null;
        } catch {
          return null;
        }
      },
    },

    gate: {
      workspaceTemplates: () => rpc('gate:workspace-templates'),
      materializeWorkspace: (request) => rpc('gate:materialize-workspace', request),
      inspect: (target) => rpc('gate:inspect', target),
      discoverClosure: (located) => rpc('gate:discover-closure', located),
      scanFor: (folder, names) => rpc('gate:scan-for', folder, names),
      missingLocations: (entry) => rpc('gate:missing-locations', entry),
      locateMembers: (entries) => rpc('gate:locate-members', entries),
      scaffoldEntry: (dir, name) => rpc('gate:scaffold-entry', dir, name),
      createWorkspace: (dir, name, deps) => rpc('gate:create-workspace', dir, name, deps),
    },

    surface: {
      open: async () => ({ ok: false, error: 'Multi-window floated surfaces require standalone Electron au-host.' }),
      close: async () => {},
      focusMain: () => {},
      onReady: () => () => {},
      onClosed: () => () => {},
      onCrashed: () => () => {},
      onCloseRequested: () => () => {},
      sendCommand: () => {},
      onEvent: () => () => {},
      ready: () => {},
      onInit: () => () => {},
      onCommand: () => () => {},
      sendEvent: () => {},
    },

    terminalPreferences: {
      get: () => rpc('terminal:preferences'),
      save: (value) => rpc('terminal:save-preferences', value),
      subscribe: (listener) => onEvent('terminal:preferences-changed', (v) => listener(v)),
    },

    terminal: {
      attach: (_comp, _node, _opts, onData, onExit) => {
        setTimeout(() => {
          try {
            onData('\r\n\x1b[33m[au-host sidecar iframe: embedded node-pty terminals require standalone Electron au-host.]\x1b[0m\r\n');
            onExit();
          } catch {}
        }, 10);
        return {
          write: () => {},
          resize: () => {},
          send: () => {},
          detach: () => {},
          close: () => {},
        };
      },
      reconcile: () => {},
      cwd: async () => null,
    },
  };

  window.main = api;

  // Enforce Dark Mode pin across standalone :7703, Orca, and Antigravity sidecar iframes
  // (counteracts sidecar_sdk/preload.js '#fafafa' body fallback when opened outside AGY host).
  const enforceDarkMode = () => {
    try {
      const root = document.documentElement;
      root.style.colorScheme = 'dark';
      root.style.setProperty('--background', '#0d0d0c');
      root.style.setProperty('--foreground', '#e6e6e4');
      if (document.body) {
        document.body.style.background = 'var(--au-color-desk, #0b0b0c)';
        document.body.style.color = 'var(--au-color-ink-1, #e6e6e4)';
      }
    } catch {}
  };
  enforceDarkMode();
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => setTimeout(enforceDarkMode, 0));
  } else {
    setTimeout(enforceDarkMode, 0);
  }

  // Safety escape valve: if au-host ever lands on "No composition selected" with hidden chrome,
  // render a non-intrusive top-left button to jump straight back to Antigravity-Canon.
  setInterval(() => {
    try {
      const txt = document.body ? document.body.innerText : '';
      const stuck = txt.includes('No composition selected');
      let btn = document.getElementById('__au_sidecar_escape__');
      if (stuck && !btn) {
        btn = document.createElement('button');
        btn.id = '__au_sidecar_escape__';
        btn.textContent = '← Return to Antigravity-Canon';
        btn.style.cssText = 'position:fixed;top:16px;left:16px;z-index:99999;padding:8px 14px;border-radius:8px;border:1px solid #2e3342;background:#161922;color:#eceef2;font:500 13px system-ui,sans-serif;cursor:pointer;';
        btn.onclick = () => {
          const u = new URL(location.href);
          u.searchParams.delete('entry');
          if (TOKEN) u.searchParams.set('token', TOKEN);
          location.href = u.toString();
        };
        document.body.appendChild(btn);
      } else if (!stuck && btn) {
        btn.remove();
      }
    } catch {}
  }, 800);
})();
