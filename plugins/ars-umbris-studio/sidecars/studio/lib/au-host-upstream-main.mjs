import { createRequire as __auCreateRequire } from 'node:module'; const require = __auCreateRequire(import.meta.url);
var __create = Object.create;
var __defProp = Object.defineProperty;
var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
var __getOwnPropNames = Object.getOwnPropertyNames;
var __getProtoOf = Object.getPrototypeOf;
var __hasOwnProp = Object.prototype.hasOwnProperty;
var __require = /* @__PURE__ */ ((x) => typeof require !== "undefined" ? require : typeof Proxy !== "undefined" ? new Proxy(x, {
  get: (a, b) => (typeof require !== "undefined" ? require : a)[b]
}) : x)(function(x) {
  if (typeof require !== "undefined") return require.apply(this, arguments);
  throw Error('Dynamic require of "' + x + '" is not supported');
});
var __commonJS = (cb, mod) => function __require2() {
  try {
    return mod || (0, cb[__getOwnPropNames(cb)[0]])((mod = { exports: {} }).exports, mod), mod.exports;
  } catch (e) {
    throw mod = 0, e;
  }
};
var __copyProps = (to, from, except, desc) => {
  if (from && typeof from === "object" || typeof from === "function") {
    for (let key of __getOwnPropNames(from))
      if (!__hasOwnProp.call(to, key) && key !== except)
        __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
  }
  return to;
};
var __toESM = (mod, isNodeMode, target) => (target = mod != null ? __create(__getProtoOf(mod)) : {}, __copyProps(
  // If the importer is in node compatibility mode or this is not an ESM
  // file that has been converted to a CommonJS file using a Babel-
  // compatible transform (i.e. "__esModule" has not been set), then set
  // "default" to the CommonJS "module.exports" for node compatibility.
  isNodeMode || !mod || !mod.__esModule ? __defProp(target, "default", { value: mod, enumerable: true }) : target,
  mod
));

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/identity.js
var require_identity = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/identity.js"(exports) {
    "use strict";
    var ALIAS = /* @__PURE__ */ Symbol.for("yaml.alias");
    var DOC = /* @__PURE__ */ Symbol.for("yaml.document");
    var MAP = /* @__PURE__ */ Symbol.for("yaml.map");
    var PAIR = /* @__PURE__ */ Symbol.for("yaml.pair");
    var SCALAR = /* @__PURE__ */ Symbol.for("yaml.scalar");
    var SEQ = /* @__PURE__ */ Symbol.for("yaml.seq");
    var NODE_TYPE = /* @__PURE__ */ Symbol.for("yaml.node.type");
    var isAlias = (node) => !!node && typeof node === "object" && node[NODE_TYPE] === ALIAS;
    var isDocument = (node) => !!node && typeof node === "object" && node[NODE_TYPE] === DOC;
    var isMap = (node) => !!node && typeof node === "object" && node[NODE_TYPE] === MAP;
    var isPair = (node) => !!node && typeof node === "object" && node[NODE_TYPE] === PAIR;
    var isScalar = (node) => !!node && typeof node === "object" && node[NODE_TYPE] === SCALAR;
    var isSeq = (node) => !!node && typeof node === "object" && node[NODE_TYPE] === SEQ;
    function isCollection(node) {
      if (node && typeof node === "object")
        switch (node[NODE_TYPE]) {
          case MAP:
          case SEQ:
            return true;
        }
      return false;
    }
    function isNode(node) {
      if (node && typeof node === "object")
        switch (node[NODE_TYPE]) {
          case ALIAS:
          case MAP:
          case SCALAR:
          case SEQ:
            return true;
        }
      return false;
    }
    var hasAnchor = (node) => (isScalar(node) || isCollection(node)) && !!node.anchor;
    exports.ALIAS = ALIAS;
    exports.DOC = DOC;
    exports.MAP = MAP;
    exports.NODE_TYPE = NODE_TYPE;
    exports.PAIR = PAIR;
    exports.SCALAR = SCALAR;
    exports.SEQ = SEQ;
    exports.hasAnchor = hasAnchor;
    exports.isAlias = isAlias;
    exports.isCollection = isCollection;
    exports.isDocument = isDocument;
    exports.isMap = isMap;
    exports.isNode = isNode;
    exports.isPair = isPair;
    exports.isScalar = isScalar;
    exports.isSeq = isSeq;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/visit.js
var require_visit = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/visit.js"(exports) {
    "use strict";
    var identity = require_identity();
    var BREAK = /* @__PURE__ */ Symbol("break visit");
    var SKIP = /* @__PURE__ */ Symbol("skip children");
    var REMOVE = /* @__PURE__ */ Symbol("remove node");
    function visit(node, visitor) {
      const visitor_ = initVisitor(visitor);
      if (identity.isDocument(node)) {
        const cd = visit_(null, node.contents, visitor_, Object.freeze([node]));
        if (cd === REMOVE)
          node.contents = null;
      } else
        visit_(null, node, visitor_, Object.freeze([]));
    }
    visit.BREAK = BREAK;
    visit.SKIP = SKIP;
    visit.REMOVE = REMOVE;
    function visit_(key, node, visitor, path13) {
      const ctrl = callVisitor(key, node, visitor, path13);
      if (identity.isNode(ctrl) || identity.isPair(ctrl)) {
        replaceNode(key, path13, ctrl);
        return visit_(key, ctrl, visitor, path13);
      }
      if (typeof ctrl !== "symbol") {
        if (identity.isCollection(node)) {
          path13 = Object.freeze(path13.concat(node));
          for (let i = 0; i < node.items.length; ++i) {
            const ci = visit_(i, node.items[i], visitor, path13);
            if (typeof ci === "number")
              i = ci - 1;
            else if (ci === BREAK)
              return BREAK;
            else if (ci === REMOVE) {
              node.items.splice(i, 1);
              i -= 1;
            }
          }
        } else if (identity.isPair(node)) {
          path13 = Object.freeze(path13.concat(node));
          const ck = visit_("key", node.key, visitor, path13);
          if (ck === BREAK)
            return BREAK;
          else if (ck === REMOVE)
            node.key = null;
          const cv = visit_("value", node.value, visitor, path13);
          if (cv === BREAK)
            return BREAK;
          else if (cv === REMOVE)
            node.value = null;
        }
      }
      return ctrl;
    }
    async function visitAsync(node, visitor) {
      const visitor_ = initVisitor(visitor);
      if (identity.isDocument(node)) {
        const cd = await visitAsync_(null, node.contents, visitor_, Object.freeze([node]));
        if (cd === REMOVE)
          node.contents = null;
      } else
        await visitAsync_(null, node, visitor_, Object.freeze([]));
    }
    visitAsync.BREAK = BREAK;
    visitAsync.SKIP = SKIP;
    visitAsync.REMOVE = REMOVE;
    async function visitAsync_(key, node, visitor, path13) {
      const ctrl = await callVisitor(key, node, visitor, path13);
      if (identity.isNode(ctrl) || identity.isPair(ctrl)) {
        replaceNode(key, path13, ctrl);
        return visitAsync_(key, ctrl, visitor, path13);
      }
      if (typeof ctrl !== "symbol") {
        if (identity.isCollection(node)) {
          path13 = Object.freeze(path13.concat(node));
          for (let i = 0; i < node.items.length; ++i) {
            const ci = await visitAsync_(i, node.items[i], visitor, path13);
            if (typeof ci === "number")
              i = ci - 1;
            else if (ci === BREAK)
              return BREAK;
            else if (ci === REMOVE) {
              node.items.splice(i, 1);
              i -= 1;
            }
          }
        } else if (identity.isPair(node)) {
          path13 = Object.freeze(path13.concat(node));
          const ck = await visitAsync_("key", node.key, visitor, path13);
          if (ck === BREAK)
            return BREAK;
          else if (ck === REMOVE)
            node.key = null;
          const cv = await visitAsync_("value", node.value, visitor, path13);
          if (cv === BREAK)
            return BREAK;
          else if (cv === REMOVE)
            node.value = null;
        }
      }
      return ctrl;
    }
    function initVisitor(visitor) {
      if (typeof visitor === "object" && (visitor.Collection || visitor.Node || visitor.Value)) {
        return Object.assign({
          Alias: visitor.Node,
          Map: visitor.Node,
          Scalar: visitor.Node,
          Seq: visitor.Node
        }, visitor.Value && {
          Map: visitor.Value,
          Scalar: visitor.Value,
          Seq: visitor.Value
        }, visitor.Collection && {
          Map: visitor.Collection,
          Seq: visitor.Collection
        }, visitor);
      }
      return visitor;
    }
    function callVisitor(key, node, visitor, path13) {
      if (typeof visitor === "function")
        return visitor(key, node, path13);
      if (identity.isMap(node))
        return visitor.Map?.(key, node, path13);
      if (identity.isSeq(node))
        return visitor.Seq?.(key, node, path13);
      if (identity.isPair(node))
        return visitor.Pair?.(key, node, path13);
      if (identity.isScalar(node))
        return visitor.Scalar?.(key, node, path13);
      if (identity.isAlias(node))
        return visitor.Alias?.(key, node, path13);
      return void 0;
    }
    function replaceNode(key, path13, node) {
      const parent = path13[path13.length - 1];
      if (identity.isCollection(parent)) {
        parent.items[key] = node;
      } else if (identity.isPair(parent)) {
        if (key === "key")
          parent.key = node;
        else
          parent.value = node;
      } else if (identity.isDocument(parent)) {
        parent.contents = node;
      } else {
        const pt = identity.isAlias(parent) ? "alias" : "scalar";
        throw new Error(`Cannot replace node with ${pt} parent`);
      }
    }
    exports.visit = visit;
    exports.visitAsync = visitAsync;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/directives.js
var require_directives = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/directives.js"(exports) {
    "use strict";
    var identity = require_identity();
    var visit = require_visit();
    var escapeChars = {
      "!": "%21",
      ",": "%2C",
      "[": "%5B",
      "]": "%5D",
      "{": "%7B",
      "}": "%7D"
    };
    var escapeTagName = (tn) => tn.replace(/[!,[\]{}]/g, (ch) => escapeChars[ch]);
    var Directives = class _Directives {
      constructor(yaml, tags) {
        this.docStart = null;
        this.docEnd = false;
        this.yaml = Object.assign({}, _Directives.defaultYaml, yaml);
        this.tags = Object.assign({}, _Directives.defaultTags, tags);
      }
      clone() {
        const copy = new _Directives(this.yaml, this.tags);
        copy.docStart = this.docStart;
        return copy;
      }
      /**
       * During parsing, get a Directives instance for the current document and
       * update the stream state according to the current version's spec.
       */
      atDocument() {
        const res = new _Directives(this.yaml, this.tags);
        switch (this.yaml.version) {
          case "1.1":
            this.atNextDocument = true;
            break;
          case "1.2":
            this.atNextDocument = false;
            this.yaml = {
              explicit: _Directives.defaultYaml.explicit,
              version: "1.2"
            };
            this.tags = Object.assign({}, _Directives.defaultTags);
            break;
        }
        return res;
      }
      /**
       * @param onError - May be called even if the action was successful
       * @returns `true` on success
       */
      add(line, onError) {
        if (this.atNextDocument) {
          this.yaml = { explicit: _Directives.defaultYaml.explicit, version: "1.1" };
          this.tags = Object.assign({}, _Directives.defaultTags);
          this.atNextDocument = false;
        }
        const parts = line.trim().split(/[ \t]+/);
        const name = parts.shift();
        switch (name) {
          case "%TAG": {
            if (parts.length !== 2) {
              onError(0, "%TAG directive should contain exactly two parts");
              if (parts.length < 2)
                return false;
            }
            const [handle, prefix] = parts;
            this.tags[handle] = prefix;
            return true;
          }
          case "%YAML": {
            this.yaml.explicit = true;
            if (parts.length !== 1) {
              onError(0, "%YAML directive should contain exactly one part");
              return false;
            }
            const [version] = parts;
            if (version === "1.1" || version === "1.2") {
              this.yaml.version = version;
              return true;
            } else {
              const isValid = /^\d+\.\d+$/.test(version);
              onError(6, `Unsupported YAML version ${version}`, isValid);
              return false;
            }
          }
          default:
            onError(0, `Unknown directive ${name}`, true);
            return false;
        }
      }
      /**
       * Resolves a tag, matching handles to those defined in %TAG directives.
       *
       * @returns Resolved tag, which may also be the non-specific tag `'!'` or a
       *   `'!local'` tag, or `null` if unresolvable.
       */
      tagName(source, onError) {
        if (source === "!")
          return "!";
        if (source[0] !== "!") {
          onError(`Not a valid tag: ${source}`);
          return null;
        }
        if (source[1] === "<") {
          const verbatim = source.slice(2, -1);
          if (verbatim === "!" || verbatim === "!!") {
            onError(`Verbatim tags aren't resolved, so ${source} is invalid.`);
            return null;
          }
          if (source[source.length - 1] !== ">")
            onError("Verbatim tags must end with a >");
          return verbatim;
        }
        const [, handle, suffix] = source.match(/^(.*!)([^!]*)$/s);
        if (!suffix)
          onError(`The ${source} tag has no suffix`);
        const prefix = this.tags[handle];
        if (prefix) {
          try {
            return prefix + decodeURIComponent(suffix);
          } catch (error) {
            onError(String(error));
            return null;
          }
        }
        if (handle === "!")
          return source;
        onError(`Could not resolve tag: ${source}`);
        return null;
      }
      /**
       * Given a fully resolved tag, returns its printable string form,
       * taking into account current tag prefixes and defaults.
       */
      tagString(tag) {
        for (const [handle, prefix] of Object.entries(this.tags)) {
          if (tag.startsWith(prefix))
            return handle + escapeTagName(tag.substring(prefix.length));
        }
        return tag[0] === "!" ? tag : `!<${tag}>`;
      }
      toString(doc) {
        const lines = this.yaml.explicit ? [`%YAML ${this.yaml.version || "1.2"}`] : [];
        const tagEntries = Object.entries(this.tags);
        let tagNames;
        if (doc && tagEntries.length > 0 && identity.isNode(doc.contents)) {
          const tags = {};
          visit.visit(doc.contents, (_key, node) => {
            if (identity.isNode(node) && node.tag)
              tags[node.tag] = true;
          });
          tagNames = Object.keys(tags);
        } else
          tagNames = [];
        for (const [handle, prefix] of tagEntries) {
          if (handle === "!!" && prefix === "tag:yaml.org,2002:")
            continue;
          if (!doc || tagNames.some((tn) => tn.startsWith(prefix)))
            lines.push(`%TAG ${handle} ${prefix}`);
        }
        return lines.join("\n");
      }
    };
    Directives.defaultYaml = { explicit: false, version: "1.2" };
    Directives.defaultTags = { "!!": "tag:yaml.org,2002:" };
    exports.Directives = Directives;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/anchors.js
var require_anchors = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/anchors.js"(exports) {
    "use strict";
    var identity = require_identity();
    var visit = require_visit();
    function anchorIsValid(anchor) {
      if (/[\x00-\x19\s,[\]{}]/.test(anchor)) {
        const sa = JSON.stringify(anchor);
        const msg = `Anchor must not contain whitespace or control characters: ${sa}`;
        throw new Error(msg);
      }
      return true;
    }
    function anchorNames(root) {
      const anchors = /* @__PURE__ */ new Set();
      visit.visit(root, {
        Value(_key, node) {
          if (node.anchor)
            anchors.add(node.anchor);
        }
      });
      return anchors;
    }
    function findNewAnchor(prefix, exclude) {
      for (let i = 1; true; ++i) {
        const name = `${prefix}${i}`;
        if (!exclude.has(name))
          return name;
      }
    }
    function createNodeAnchors(doc, prefix) {
      const aliasObjects = [];
      const sourceObjects = /* @__PURE__ */ new Map();
      let prevAnchors = null;
      return {
        onAnchor: (source) => {
          aliasObjects.push(source);
          prevAnchors ?? (prevAnchors = anchorNames(doc));
          const anchor = findNewAnchor(prefix, prevAnchors);
          prevAnchors.add(anchor);
          return anchor;
        },
        /**
         * With circular references, the source node is only resolved after all
         * of its child nodes are. This is why anchors are set only after all of
         * the nodes have been created.
         */
        setAnchors: () => {
          for (const source of aliasObjects) {
            const ref = sourceObjects.get(source);
            if (typeof ref === "object" && ref.anchor && (identity.isScalar(ref.node) || identity.isCollection(ref.node))) {
              ref.node.anchor = ref.anchor;
            } else {
              const error = new Error("Failed to resolve repeated object (this should not happen)");
              error.source = source;
              throw error;
            }
          }
        },
        sourceObjects
      };
    }
    exports.anchorIsValid = anchorIsValid;
    exports.anchorNames = anchorNames;
    exports.createNodeAnchors = createNodeAnchors;
    exports.findNewAnchor = findNewAnchor;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/applyReviver.js
var require_applyReviver = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/applyReviver.js"(exports) {
    "use strict";
    function applyReviver(reviver, obj, key, val) {
      if (val && typeof val === "object") {
        if (Array.isArray(val)) {
          for (let i = 0, len = val.length; i < len; ++i) {
            const v0 = val[i];
            const v1 = applyReviver(reviver, val, String(i), v0);
            if (v1 === void 0)
              delete val[i];
            else if (v1 !== v0)
              val[i] = v1;
          }
        } else if (val instanceof Map) {
          for (const k of Array.from(val.keys())) {
            const v0 = val.get(k);
            const v1 = applyReviver(reviver, val, k, v0);
            if (v1 === void 0)
              val.delete(k);
            else if (v1 !== v0)
              val.set(k, v1);
          }
        } else if (val instanceof Set) {
          for (const v0 of Array.from(val)) {
            const v1 = applyReviver(reviver, val, v0, v0);
            if (v1 === void 0)
              val.delete(v0);
            else if (v1 !== v0) {
              val.delete(v0);
              val.add(v1);
            }
          }
        } else {
          for (const [k, v0] of Object.entries(val)) {
            const v1 = applyReviver(reviver, val, k, v0);
            if (v1 === void 0)
              delete val[k];
            else if (v1 !== v0)
              val[k] = v1;
          }
        }
      }
      return reviver.call(obj, key, val);
    }
    exports.applyReviver = applyReviver;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/toJS.js
var require_toJS = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/toJS.js"(exports) {
    "use strict";
    var identity = require_identity();
    function toJS(value, arg, ctx) {
      if (Array.isArray(value))
        return value.map((v, i) => toJS(v, String(i), ctx));
      if (value && typeof value.toJSON === "function") {
        if (!ctx || !identity.hasAnchor(value))
          return value.toJSON(arg, ctx);
        const data = { aliasCount: 0, count: 1, res: void 0 };
        ctx.anchors.set(value, data);
        ctx.onCreate = (res2) => {
          data.res = res2;
          delete ctx.onCreate;
        };
        const res = value.toJSON(arg, ctx);
        if (ctx.onCreate)
          ctx.onCreate(res);
        return res;
      }
      if (typeof value === "bigint" && !ctx?.keep)
        return Number(value);
      return value;
    }
    exports.toJS = toJS;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Node.js
var require_Node = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Node.js"(exports) {
    "use strict";
    var applyReviver = require_applyReviver();
    var identity = require_identity();
    var toJS = require_toJS();
    var NodeBase = class {
      constructor(type) {
        Object.defineProperty(this, identity.NODE_TYPE, { value: type });
      }
      /** Create a copy of this node.  */
      clone() {
        const copy = Object.create(Object.getPrototypeOf(this), Object.getOwnPropertyDescriptors(this));
        if (this.range)
          copy.range = this.range.slice();
        return copy;
      }
      /** A plain JavaScript representation of this node. */
      toJS(doc, { mapAsMap, maxAliasCount, onAnchor, reviver } = {}) {
        if (!identity.isDocument(doc))
          throw new TypeError("A document argument is required");
        const ctx = {
          anchors: /* @__PURE__ */ new Map(),
          doc,
          keep: true,
          mapAsMap: mapAsMap === true,
          mapKeyWarned: false,
          maxAliasCount: typeof maxAliasCount === "number" ? maxAliasCount : 100
        };
        const res = toJS.toJS(this, "", ctx);
        if (typeof onAnchor === "function")
          for (const { count, res: res2 } of ctx.anchors.values())
            onAnchor(res2, count);
        return typeof reviver === "function" ? applyReviver.applyReviver(reviver, { "": res }, "", res) : res;
      }
    };
    exports.NodeBase = NodeBase;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Alias.js
var require_Alias = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Alias.js"(exports) {
    "use strict";
    var anchors = require_anchors();
    var visit = require_visit();
    var identity = require_identity();
    var Node = require_Node();
    var toJS = require_toJS();
    var Alias = class extends Node.NodeBase {
      constructor(source) {
        super(identity.ALIAS);
        this.source = source;
        Object.defineProperty(this, "tag", {
          set() {
            throw new Error("Alias nodes cannot have tags");
          }
        });
      }
      /**
       * Resolve the value of this alias within `doc`, finding the last
       * instance of the `source` anchor before this node.
       */
      resolve(doc, ctx) {
        if (ctx?.maxAliasCount === 0)
          throw new ReferenceError("Alias resolution is disabled");
        let nodes;
        if (ctx?.aliasResolveCache) {
          nodes = ctx.aliasResolveCache;
        } else {
          nodes = [];
          visit.visit(doc, {
            Node: (_key, node) => {
              if (identity.isAlias(node) || identity.hasAnchor(node))
                nodes.push(node);
            }
          });
          if (ctx)
            ctx.aliasResolveCache = nodes;
        }
        let found = void 0;
        for (const node of nodes) {
          if (node === this)
            break;
          if (node.anchor === this.source)
            found = node;
        }
        return found;
      }
      toJSON(_arg, ctx) {
        if (!ctx)
          return { source: this.source };
        const { anchors: anchors2, doc, maxAliasCount } = ctx;
        const source = this.resolve(doc, ctx);
        if (!source) {
          const msg = `Unresolved alias (the anchor must be set before the alias): ${this.source}`;
          throw new ReferenceError(msg);
        }
        let data = anchors2.get(source);
        if (!data) {
          toJS.toJS(source, null, ctx);
          data = anchors2.get(source);
        }
        if (data?.res === void 0) {
          const msg = "This should not happen: Alias anchor was not resolved?";
          throw new ReferenceError(msg);
        }
        if (maxAliasCount >= 0) {
          data.count += 1;
          if (data.aliasCount === 0)
            data.aliasCount = getAliasCount(doc, source, anchors2);
          if (data.count * data.aliasCount > maxAliasCount) {
            const msg = "Excessive alias count indicates a resource exhaustion attack";
            throw new ReferenceError(msg);
          }
        }
        return data.res;
      }
      toString(ctx, _onComment, _onChompKeep) {
        const src = `*${this.source}`;
        if (ctx) {
          anchors.anchorIsValid(this.source);
          if (ctx.options.verifyAliasOrder && !ctx.anchors.has(this.source)) {
            const msg = `Unresolved alias (the anchor must be set before the alias): ${this.source}`;
            throw new Error(msg);
          }
          if (ctx.implicitKey)
            return `${src} `;
        }
        return src;
      }
    };
    function getAliasCount(doc, node, anchors2) {
      if (identity.isAlias(node)) {
        const source = node.resolve(doc);
        const anchor = anchors2 && source && anchors2.get(source);
        return anchor ? anchor.count * anchor.aliasCount : 0;
      } else if (identity.isCollection(node)) {
        let count = 0;
        for (const item of node.items) {
          const c = getAliasCount(doc, item, anchors2);
          if (c > count)
            count = c;
        }
        return count;
      } else if (identity.isPair(node)) {
        const kc = getAliasCount(doc, node.key, anchors2);
        const vc = getAliasCount(doc, node.value, anchors2);
        return Math.max(kc, vc);
      }
      return 1;
    }
    exports.Alias = Alias;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Scalar.js
var require_Scalar = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Scalar.js"(exports) {
    "use strict";
    var identity = require_identity();
    var Node = require_Node();
    var toJS = require_toJS();
    var isScalarValue = (value) => !value || typeof value !== "function" && typeof value !== "object";
    var Scalar2 = class extends Node.NodeBase {
      constructor(value) {
        super(identity.SCALAR);
        this.value = value;
      }
      toJSON(arg, ctx) {
        return ctx?.keep ? this.value : toJS.toJS(this.value, arg, ctx);
      }
      toString() {
        return String(this.value);
      }
    };
    Scalar2.BLOCK_FOLDED = "BLOCK_FOLDED";
    Scalar2.BLOCK_LITERAL = "BLOCK_LITERAL";
    Scalar2.PLAIN = "PLAIN";
    Scalar2.QUOTE_DOUBLE = "QUOTE_DOUBLE";
    Scalar2.QUOTE_SINGLE = "QUOTE_SINGLE";
    exports.Scalar = Scalar2;
    exports.isScalarValue = isScalarValue;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/createNode.js
var require_createNode = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/createNode.js"(exports) {
    "use strict";
    var Alias = require_Alias();
    var identity = require_identity();
    var Scalar2 = require_Scalar();
    var defaultTagPrefix = "tag:yaml.org,2002:";
    function findTagObject(value, tagName, tags) {
      if (tagName) {
        const match = tags.filter((t) => t.tag === tagName);
        const tagObj = match.find((t) => !t.format) ?? match[0];
        if (!tagObj)
          throw new Error(`Tag ${tagName} not found`);
        return tagObj;
      }
      return tags.find((t) => t.identify?.(value) && !t.format);
    }
    function createNode(value, tagName, ctx) {
      if (identity.isDocument(value))
        value = value.contents;
      if (identity.isNode(value))
        return value;
      if (identity.isPair(value)) {
        const map = ctx.schema[identity.MAP].createNode?.(ctx.schema, null, ctx);
        map.items.push(value);
        return map;
      }
      if (value instanceof String || value instanceof Number || value instanceof Boolean || typeof BigInt !== "undefined" && value instanceof BigInt) {
        value = value.valueOf();
      }
      const { aliasDuplicateObjects, onAnchor, onTagObj, schema, sourceObjects } = ctx;
      let ref = void 0;
      if (aliasDuplicateObjects && value && typeof value === "object") {
        ref = sourceObjects.get(value);
        if (ref) {
          ref.anchor ?? (ref.anchor = onAnchor(value));
          return new Alias.Alias(ref.anchor);
        } else {
          ref = { anchor: null, node: null };
          sourceObjects.set(value, ref);
        }
      }
      if (tagName?.startsWith("!!"))
        tagName = defaultTagPrefix + tagName.slice(2);
      let tagObj = findTagObject(value, tagName, schema.tags);
      if (!tagObj) {
        if (value && typeof value.toJSON === "function") {
          value = value.toJSON();
        }
        if (!value || typeof value !== "object") {
          const node2 = new Scalar2.Scalar(value);
          if (ref)
            ref.node = node2;
          return node2;
        }
        tagObj = value instanceof Map ? schema[identity.MAP] : Symbol.iterator in Object(value) ? schema[identity.SEQ] : schema[identity.MAP];
      }
      if (onTagObj) {
        onTagObj(tagObj);
        delete ctx.onTagObj;
      }
      const node = tagObj?.createNode ? tagObj.createNode(ctx.schema, value, ctx) : typeof tagObj?.nodeClass?.from === "function" ? tagObj.nodeClass.from(ctx.schema, value, ctx) : new Scalar2.Scalar(value);
      if (tagName)
        node.tag = tagName;
      else if (!tagObj.default)
        node.tag = tagObj.tag;
      if (ref)
        ref.node = node;
      return node;
    }
    exports.createNode = createNode;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Collection.js
var require_Collection = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Collection.js"(exports) {
    "use strict";
    var createNode = require_createNode();
    var identity = require_identity();
    var Node = require_Node();
    function collectionFromPath(schema, path13, value) {
      let v = value;
      for (let i = path13.length - 1; i >= 0; --i) {
        const k = path13[i];
        if (typeof k === "number" && Number.isInteger(k) && k >= 0) {
          const a = [];
          a[k] = v;
          v = a;
        } else {
          v = /* @__PURE__ */ new Map([[k, v]]);
        }
      }
      return createNode.createNode(v, void 0, {
        aliasDuplicateObjects: false,
        keepUndefined: false,
        onAnchor: () => {
          throw new Error("This should not happen, please report a bug.");
        },
        schema,
        sourceObjects: /* @__PURE__ */ new Map()
      });
    }
    var isEmptyPath = (path13) => path13 == null || typeof path13 === "object" && !!path13[Symbol.iterator]().next().done;
    var Collection = class extends Node.NodeBase {
      constructor(type, schema) {
        super(type);
        Object.defineProperty(this, "schema", {
          value: schema,
          configurable: true,
          enumerable: false,
          writable: true
        });
      }
      /**
       * Create a copy of this collection.
       *
       * @param schema - If defined, overwrites the original's schema
       */
      clone(schema) {
        const copy = Object.create(Object.getPrototypeOf(this), Object.getOwnPropertyDescriptors(this));
        if (schema)
          copy.schema = schema;
        copy.items = copy.items.map((it) => identity.isNode(it) || identity.isPair(it) ? it.clone(schema) : it);
        if (this.range)
          copy.range = this.range.slice();
        return copy;
      }
      /**
       * Adds a value to the collection. For `!!map` and `!!omap` the value must
       * be a Pair instance or a `{ key, value }` object, which may not have a key
       * that already exists in the map.
       */
      addIn(path13, value) {
        if (isEmptyPath(path13))
          this.add(value);
        else {
          const [key, ...rest] = path13;
          const node = this.get(key, true);
          if (identity.isCollection(node))
            node.addIn(rest, value);
          else if (node === void 0 && this.schema)
            this.set(key, collectionFromPath(this.schema, rest, value));
          else
            throw new Error(`Expected YAML collection at ${key}. Remaining path: ${rest}`);
        }
      }
      /**
       * Removes a value from the collection.
       * @returns `true` if the item was found and removed.
       */
      deleteIn(path13) {
        const [key, ...rest] = path13;
        if (rest.length === 0)
          return this.delete(key);
        const node = this.get(key, true);
        if (identity.isCollection(node))
          return node.deleteIn(rest);
        else
          throw new Error(`Expected YAML collection at ${key}. Remaining path: ${rest}`);
      }
      /**
       * Returns item at `key`, or `undefined` if not found. By default unwraps
       * scalar values from their surrounding node; to disable set `keepScalar` to
       * `true` (collections are always returned intact).
       */
      getIn(path13, keepScalar) {
        const [key, ...rest] = path13;
        const node = this.get(key, true);
        if (rest.length === 0)
          return !keepScalar && identity.isScalar(node) ? node.value : node;
        else
          return identity.isCollection(node) ? node.getIn(rest, keepScalar) : void 0;
      }
      hasAllNullValues(allowScalar) {
        return this.items.every((node) => {
          if (!identity.isPair(node))
            return false;
          const n = node.value;
          return n == null || allowScalar && identity.isScalar(n) && n.value == null && !n.commentBefore && !n.comment && !n.tag;
        });
      }
      /**
       * Checks if the collection includes a value with the key `key`.
       */
      hasIn(path13) {
        const [key, ...rest] = path13;
        if (rest.length === 0)
          return this.has(key);
        const node = this.get(key, true);
        return identity.isCollection(node) ? node.hasIn(rest) : false;
      }
      /**
       * Sets a value in this collection. For `!!set`, `value` needs to be a
       * boolean to add/remove the item from the set.
       */
      setIn(path13, value) {
        const [key, ...rest] = path13;
        if (rest.length === 0) {
          this.set(key, value);
        } else {
          const node = this.get(key, true);
          if (identity.isCollection(node))
            node.setIn(rest, value);
          else if (node === void 0 && this.schema)
            this.set(key, collectionFromPath(this.schema, rest, value));
          else
            throw new Error(`Expected YAML collection at ${key}. Remaining path: ${rest}`);
        }
      }
    };
    exports.Collection = Collection;
    exports.collectionFromPath = collectionFromPath;
    exports.isEmptyPath = isEmptyPath;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyComment.js
var require_stringifyComment = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyComment.js"(exports) {
    "use strict";
    var stringifyComment = (str) => str.replace(/^(?!$)(?: $)?/gm, "#");
    function indentComment(comment, indent) {
      if (/^\n+$/.test(comment))
        return comment.substring(1);
      return indent ? comment.replace(/^(?! *$)/gm, indent) : comment;
    }
    var lineComment = (str, indent, comment) => str.endsWith("\n") ? indentComment(comment, indent) : comment.includes("\n") ? "\n" + indentComment(comment, indent) : (str.endsWith(" ") ? "" : " ") + comment;
    exports.indentComment = indentComment;
    exports.lineComment = lineComment;
    exports.stringifyComment = stringifyComment;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/foldFlowLines.js
var require_foldFlowLines = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/foldFlowLines.js"(exports) {
    "use strict";
    var FOLD_FLOW = "flow";
    var FOLD_BLOCK = "block";
    var FOLD_QUOTED = "quoted";
    function foldFlowLines(text, indent, mode = "flow", { indentAtStart, lineWidth = 80, minContentWidth = 20, onFold, onOverflow } = {}) {
      if (!lineWidth || lineWidth < 0)
        return text;
      if (lineWidth < minContentWidth)
        minContentWidth = 0;
      const endStep = Math.max(1 + minContentWidth, 1 + lineWidth - indent.length);
      if (text.length <= endStep)
        return text;
      const folds = [];
      const escapedFolds = {};
      let end = lineWidth - indent.length;
      if (typeof indentAtStart === "number") {
        if (indentAtStart > lineWidth - Math.max(2, minContentWidth))
          folds.push(0);
        else
          end = lineWidth - indentAtStart;
      }
      let split = void 0;
      let prev = void 0;
      let overflow = false;
      let i = -1;
      let escStart = -1;
      let escEnd = -1;
      if (mode === FOLD_BLOCK) {
        i = consumeMoreIndentedLines(text, i, indent.length);
        if (i !== -1)
          end = i + endStep;
      }
      for (let ch; ch = text[i += 1]; ) {
        if (mode === FOLD_QUOTED && ch === "\\") {
          escStart = i;
          switch (text[i + 1]) {
            case "x":
              i += 3;
              break;
            case "u":
              i += 5;
              break;
            case "U":
              i += 9;
              break;
            default:
              i += 1;
          }
          escEnd = i;
        }
        if (ch === "\n") {
          if (mode === FOLD_BLOCK)
            i = consumeMoreIndentedLines(text, i, indent.length);
          end = i + indent.length + endStep;
          split = void 0;
        } else {
          if (ch === " " && prev && prev !== " " && prev !== "\n" && prev !== "	") {
            const next = text[i + 1];
            if (next && next !== " " && next !== "\n" && next !== "	")
              split = i;
          }
          if (i >= end) {
            if (split) {
              folds.push(split);
              end = split + endStep;
              split = void 0;
            } else if (mode === FOLD_QUOTED) {
              while (prev === " " || prev === "	") {
                prev = ch;
                ch = text[i += 1];
                overflow = true;
              }
              const j = i > escEnd + 1 ? i - 2 : escStart - 1;
              if (escapedFolds[j])
                return text;
              folds.push(j);
              escapedFolds[j] = true;
              end = j + endStep;
              split = void 0;
            } else {
              overflow = true;
            }
          }
        }
        prev = ch;
      }
      if (overflow && onOverflow)
        onOverflow();
      if (folds.length === 0)
        return text;
      if (onFold)
        onFold();
      let res = text.slice(0, folds[0]);
      for (let i2 = 0; i2 < folds.length; ++i2) {
        const fold = folds[i2];
        const end2 = folds[i2 + 1] || text.length;
        if (fold === 0)
          res = `
${indent}${text.slice(0, end2)}`;
        else {
          if (mode === FOLD_QUOTED && escapedFolds[fold])
            res += `${text[fold]}\\`;
          res += `
${indent}${text.slice(fold + 1, end2)}`;
        }
      }
      return res;
    }
    function consumeMoreIndentedLines(text, i, indent) {
      let end = i;
      let start = i + 1;
      let ch = text[start];
      while (ch === " " || ch === "	") {
        if (i < start + indent) {
          ch = text[++i];
        } else {
          do {
            ch = text[++i];
          } while (ch && ch !== "\n");
          end = i;
          start = i + 1;
          ch = text[start];
        }
      }
      return end;
    }
    exports.FOLD_BLOCK = FOLD_BLOCK;
    exports.FOLD_FLOW = FOLD_FLOW;
    exports.FOLD_QUOTED = FOLD_QUOTED;
    exports.foldFlowLines = foldFlowLines;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyString.js
var require_stringifyString = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyString.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    var foldFlowLines = require_foldFlowLines();
    var getFoldOptions = (ctx, isBlock) => ({
      indentAtStart: isBlock ? ctx.indent.length : ctx.indentAtStart,
      lineWidth: ctx.options.lineWidth,
      minContentWidth: ctx.options.minContentWidth
    });
    var containsDocumentMarker = (str) => /^(%|---|\.\.\.)/m.test(str);
    function lineLengthOverLimit(str, lineWidth, indentLength) {
      if (!lineWidth || lineWidth < 0)
        return false;
      const limit = lineWidth - indentLength;
      const strLen = str.length;
      if (strLen <= limit)
        return false;
      for (let i = 0, start = 0; i < strLen; ++i) {
        if (str[i] === "\n") {
          if (i - start > limit)
            return true;
          start = i + 1;
          if (strLen - start <= limit)
            return false;
        }
      }
      return true;
    }
    function doubleQuotedString(value, ctx) {
      const json = JSON.stringify(value);
      if (ctx.options.doubleQuotedAsJSON)
        return json;
      const { implicitKey } = ctx;
      const minMultiLineLength = ctx.options.doubleQuotedMinMultiLineLength;
      const indent = ctx.indent || (containsDocumentMarker(value) ? "  " : "");
      let str = "";
      let start = 0;
      for (let i = 0, ch = json[i]; ch; ch = json[++i]) {
        if (ch === " " && json[i + 1] === "\\" && json[i + 2] === "n") {
          str += json.slice(start, i) + "\\ ";
          i += 1;
          start = i;
          ch = "\\";
        }
        if (ch === "\\")
          switch (json[i + 1]) {
            case "u":
              {
                str += json.slice(start, i);
                const code = json.substr(i + 2, 4);
                switch (code) {
                  case "0000":
                    str += "\\0";
                    break;
                  case "0007":
                    str += "\\a";
                    break;
                  case "000b":
                    str += "\\v";
                    break;
                  case "001b":
                    str += "\\e";
                    break;
                  case "0085":
                    str += "\\N";
                    break;
                  case "00a0":
                    str += "\\_";
                    break;
                  case "2028":
                    str += "\\L";
                    break;
                  case "2029":
                    str += "\\P";
                    break;
                  default:
                    if (code.substr(0, 2) === "00")
                      str += "\\x" + code.substr(2);
                    else
                      str += json.substr(i, 6);
                }
                i += 5;
                start = i + 1;
              }
              break;
            case "n":
              if (implicitKey || json[i + 2] === '"' || json.length < minMultiLineLength) {
                i += 1;
              } else {
                str += json.slice(start, i) + "\n\n";
                while (json[i + 2] === "\\" && json[i + 3] === "n" && json[i + 4] !== '"') {
                  str += "\n";
                  i += 2;
                }
                str += indent;
                if (json[i + 2] === " ")
                  str += "\\";
                i += 1;
                start = i + 1;
              }
              break;
            default:
              i += 1;
          }
      }
      str = start ? str + json.slice(start) : json;
      return implicitKey ? str : foldFlowLines.foldFlowLines(str, indent, foldFlowLines.FOLD_QUOTED, getFoldOptions(ctx, false));
    }
    function singleQuotedString(value, ctx) {
      if (ctx.options.singleQuote === false || ctx.implicitKey && value.includes("\n") || /[ \t]\n|\n[ \t]/.test(value))
        return doubleQuotedString(value, ctx);
      const indent = ctx.indent || (containsDocumentMarker(value) ? "  " : "");
      const res = "'" + value.replace(/'/g, "''").replace(/\n+/g, `$&
${indent}`) + "'";
      return ctx.implicitKey ? res : foldFlowLines.foldFlowLines(res, indent, foldFlowLines.FOLD_FLOW, getFoldOptions(ctx, false));
    }
    function quotedString(value, ctx) {
      const { singleQuote } = ctx.options;
      let qs;
      if (singleQuote === false)
        qs = doubleQuotedString;
      else {
        const hasDouble = value.includes('"');
        const hasSingle = value.includes("'");
        if (hasDouble && !hasSingle)
          qs = singleQuotedString;
        else if (hasSingle && !hasDouble)
          qs = doubleQuotedString;
        else
          qs = singleQuote ? singleQuotedString : doubleQuotedString;
      }
      return qs(value, ctx);
    }
    var blockEndNewlines;
    try {
      blockEndNewlines = new RegExp("(^|(?<!\n))\n+(?!\n|$)", "g");
    } catch {
      blockEndNewlines = /\n+(?!\n|$)/g;
    }
    function blockString({ comment, type, value }, ctx, onComment, onChompKeep) {
      const { blockQuote, commentString, lineWidth } = ctx.options;
      if (!blockQuote || /\n[\t ]+$/.test(value)) {
        return quotedString(value, ctx);
      }
      const indent = ctx.indent || (ctx.forceBlockIndent || containsDocumentMarker(value) ? "  " : "");
      const literal = blockQuote === "literal" ? true : blockQuote === "folded" || type === Scalar2.Scalar.BLOCK_FOLDED ? false : type === Scalar2.Scalar.BLOCK_LITERAL ? true : !lineLengthOverLimit(value, lineWidth, indent.length);
      if (!value)
        return literal ? "|\n" : ">\n";
      let chomp;
      let endStart;
      for (endStart = value.length; endStart > 0; --endStart) {
        const ch = value[endStart - 1];
        if (ch !== "\n" && ch !== "	" && ch !== " ")
          break;
      }
      let end = value.substring(endStart);
      const endNlPos = end.indexOf("\n");
      if (endNlPos === -1) {
        chomp = "-";
      } else if (value === end || endNlPos !== end.length - 1) {
        chomp = "+";
        if (onChompKeep)
          onChompKeep();
      } else {
        chomp = "";
      }
      if (end) {
        value = value.slice(0, -end.length);
        if (end[end.length - 1] === "\n")
          end = end.slice(0, -1);
        end = end.replace(blockEndNewlines, `$&${indent}`);
      }
      let startWithSpace = false;
      let startEnd;
      let startNlPos = -1;
      for (startEnd = 0; startEnd < value.length; ++startEnd) {
        const ch = value[startEnd];
        if (ch === " ")
          startWithSpace = true;
        else if (ch === "\n")
          startNlPos = startEnd;
        else
          break;
      }
      let start = value.substring(0, startNlPos < startEnd ? startNlPos + 1 : startEnd);
      if (start) {
        value = value.substring(start.length);
        start = start.replace(/\n+/g, `$&${indent}`);
      }
      const indentSize = indent ? "2" : "1";
      let header = (startWithSpace ? indentSize : "") + chomp;
      if (comment) {
        header += " " + commentString(comment.replace(/ ?[\r\n]+/g, " "));
        if (onComment)
          onComment();
      }
      if (!literal) {
        const foldedValue = value.replace(/\n+/g, "\n$&").replace(/(?:^|\n)([\t ].*)(?:([\n\t ]*)\n(?![\n\t ]))?/g, "$1$2").replace(/\n+/g, `$&${indent}`);
        let literalFallback = false;
        const foldOptions = getFoldOptions(ctx, true);
        if (blockQuote !== "folded" && type !== Scalar2.Scalar.BLOCK_FOLDED) {
          foldOptions.onOverflow = () => {
            literalFallback = true;
          };
        }
        const body = foldFlowLines.foldFlowLines(`${start}${foldedValue}${end}`, indent, foldFlowLines.FOLD_BLOCK, foldOptions);
        if (!literalFallback)
          return `>${header}
${indent}${body}`;
      }
      value = value.replace(/\n+/g, `$&${indent}`);
      return `|${header}
${indent}${start}${value}${end}`;
    }
    function plainString(item, ctx, onComment, onChompKeep) {
      const { type, value } = item;
      const { actualString, implicitKey, indent, indentStep, inFlow } = ctx;
      if (implicitKey && value.includes("\n") || inFlow && /[[\]{},]/.test(value)) {
        return quotedString(value, ctx);
      }
      if (/^[\n\t ,[\]{}#&*!|>'"%@`]|^[?-]$|^[?-][ \t]|[\n:][ \t]|[ \t]\n|[\n\t ]#|[\n\t :]$/.test(value)) {
        return implicitKey || inFlow || !value.includes("\n") ? quotedString(value, ctx) : blockString(item, ctx, onComment, onChompKeep);
      }
      if (!implicitKey && !inFlow && type !== Scalar2.Scalar.PLAIN && value.includes("\n")) {
        return blockString(item, ctx, onComment, onChompKeep);
      }
      if (containsDocumentMarker(value)) {
        if (indent === "") {
          ctx.forceBlockIndent = true;
          return blockString(item, ctx, onComment, onChompKeep);
        } else if (implicitKey && indent === indentStep) {
          return quotedString(value, ctx);
        }
      }
      const str = value.replace(/\n+/g, `$&
${indent}`);
      if (actualString) {
        const test = (tag) => tag.default && tag.tag !== "tag:yaml.org,2002:str" && tag.test?.test(str);
        const { compat, tags } = ctx.doc.schema;
        if (tags.some(test) || compat?.some(test))
          return quotedString(value, ctx);
      }
      return implicitKey ? str : foldFlowLines.foldFlowLines(str, indent, foldFlowLines.FOLD_FLOW, getFoldOptions(ctx, false));
    }
    function stringifyString(item, ctx, onComment, onChompKeep) {
      const { implicitKey, inFlow } = ctx;
      const ss = typeof item.value === "string" ? item : Object.assign({}, item, { value: String(item.value) });
      let { type } = item;
      if (type !== Scalar2.Scalar.QUOTE_DOUBLE) {
        if (/[\x00-\x08\x0b-\x1f\x7f-\x9f\u{D800}-\u{DFFF}]/u.test(ss.value))
          type = Scalar2.Scalar.QUOTE_DOUBLE;
      }
      const _stringify = (_type) => {
        switch (_type) {
          case Scalar2.Scalar.BLOCK_FOLDED:
          case Scalar2.Scalar.BLOCK_LITERAL:
            return implicitKey || inFlow ? quotedString(ss.value, ctx) : blockString(ss, ctx, onComment, onChompKeep);
          case Scalar2.Scalar.QUOTE_DOUBLE:
            return doubleQuotedString(ss.value, ctx);
          case Scalar2.Scalar.QUOTE_SINGLE:
            return singleQuotedString(ss.value, ctx);
          case Scalar2.Scalar.PLAIN:
            return plainString(ss, ctx, onComment, onChompKeep);
          default:
            return null;
        }
      };
      let res = _stringify(type);
      if (res === null) {
        const { defaultKeyType, defaultStringType } = ctx.options;
        const t = implicitKey && defaultKeyType || defaultStringType;
        res = _stringify(t);
        if (res === null)
          throw new Error(`Unsupported default string type ${t}`);
      }
      return res;
    }
    exports.stringifyString = stringifyString;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringify.js
var require_stringify = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringify.js"(exports) {
    "use strict";
    var anchors = require_anchors();
    var identity = require_identity();
    var stringifyComment = require_stringifyComment();
    var stringifyString = require_stringifyString();
    function createStringifyContext(doc, options) {
      const opt = Object.assign({
        blockQuote: true,
        commentString: stringifyComment.stringifyComment,
        defaultKeyType: null,
        defaultStringType: "PLAIN",
        directives: null,
        doubleQuotedAsJSON: false,
        doubleQuotedMinMultiLineLength: 40,
        falseStr: "false",
        flowCollectionPadding: true,
        indentSeq: true,
        lineWidth: 80,
        minContentWidth: 20,
        nullStr: "null",
        simpleKeys: false,
        singleQuote: null,
        trailingComma: false,
        trueStr: "true",
        verifyAliasOrder: true
      }, doc.schema.toStringOptions, options);
      let inFlow;
      switch (opt.collectionStyle) {
        case "block":
          inFlow = false;
          break;
        case "flow":
          inFlow = true;
          break;
        default:
          inFlow = null;
      }
      return {
        anchors: /* @__PURE__ */ new Set(),
        doc,
        flowCollectionPadding: opt.flowCollectionPadding ? " " : "",
        indent: "",
        indentStep: typeof opt.indent === "number" ? " ".repeat(opt.indent) : "  ",
        inFlow,
        options: opt
      };
    }
    function getTagObject(tags, item) {
      if (item.tag) {
        const match = tags.filter((t) => t.tag === item.tag);
        if (match.length > 0)
          return match.find((t) => t.format === item.format) ?? match[0];
      }
      let tagObj = void 0;
      let obj;
      if (identity.isScalar(item)) {
        obj = item.value;
        let match = tags.filter((t) => t.identify?.(obj));
        if (match.length > 1) {
          const testMatch = match.filter((t) => t.test);
          if (testMatch.length > 0)
            match = testMatch;
        }
        tagObj = match.find((t) => t.format === item.format) ?? match.find((t) => !t.format);
      } else {
        obj = item;
        tagObj = tags.find((t) => t.nodeClass && obj instanceof t.nodeClass);
      }
      if (!tagObj) {
        const name = obj?.constructor?.name ?? (obj === null ? "null" : typeof obj);
        throw new Error(`Tag not resolved for ${name} value`);
      }
      return tagObj;
    }
    function stringifyProps(node, tagObj, { anchors: anchors$1, doc }) {
      if (!doc.directives)
        return "";
      const props = [];
      const anchor = (identity.isScalar(node) || identity.isCollection(node)) && node.anchor;
      if (anchor && anchors.anchorIsValid(anchor)) {
        anchors$1.add(anchor);
        props.push(`&${anchor}`);
      }
      const tag = node.tag ?? (tagObj.default ? null : tagObj.tag);
      if (tag)
        props.push(doc.directives.tagString(tag));
      return props.join(" ");
    }
    function stringify2(item, ctx, onComment, onChompKeep) {
      if (identity.isPair(item))
        return item.toString(ctx, onComment, onChompKeep);
      if (identity.isAlias(item)) {
        if (ctx.doc.directives)
          return item.toString(ctx);
        if (ctx.resolvedAliases?.has(item)) {
          throw new TypeError(`Cannot stringify circular structure without alias nodes`);
        } else {
          if (ctx.resolvedAliases)
            ctx.resolvedAliases.add(item);
          else
            ctx.resolvedAliases = /* @__PURE__ */ new Set([item]);
          item = item.resolve(ctx.doc);
        }
      }
      let tagObj = void 0;
      const node = identity.isNode(item) ? item : ctx.doc.createNode(item, { onTagObj: (o) => tagObj = o });
      tagObj ?? (tagObj = getTagObject(ctx.doc.schema.tags, node));
      const props = stringifyProps(node, tagObj, ctx);
      if (props.length > 0)
        ctx.indentAtStart = (ctx.indentAtStart ?? 0) + props.length + 1;
      const str = typeof tagObj.stringify === "function" ? tagObj.stringify(node, ctx, onComment, onChompKeep) : identity.isScalar(node) ? stringifyString.stringifyString(node, ctx, onComment, onChompKeep) : node.toString(ctx, onComment, onChompKeep);
      if (!props)
        return str;
      return identity.isScalar(node) || str[0] === "{" || str[0] === "[" ? `${props} ${str}` : `${props}
${ctx.indent}${str}`;
    }
    exports.createStringifyContext = createStringifyContext;
    exports.stringify = stringify2;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyPair.js
var require_stringifyPair = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyPair.js"(exports) {
    "use strict";
    var identity = require_identity();
    var Scalar2 = require_Scalar();
    var stringify2 = require_stringify();
    var stringifyComment = require_stringifyComment();
    function stringifyPair({ key, value }, ctx, onComment, onChompKeep) {
      const { allNullValues, doc, indent, indentStep, options: { commentString, indentSeq, simpleKeys } } = ctx;
      let keyComment = identity.isNode(key) && key.comment || null;
      if (simpleKeys) {
        if (keyComment) {
          throw new Error("With simple keys, key nodes cannot have comments");
        }
        if (identity.isCollection(key) || !identity.isNode(key) && typeof key === "object") {
          const msg = "With simple keys, collection cannot be used as a key value";
          throw new Error(msg);
        }
      }
      let explicitKey = !simpleKeys && (!key || keyComment && value == null && !ctx.inFlow || identity.isCollection(key) || (identity.isScalar(key) ? key.type === Scalar2.Scalar.BLOCK_FOLDED || key.type === Scalar2.Scalar.BLOCK_LITERAL : typeof key === "object"));
      ctx = Object.assign({}, ctx, {
        allNullValues: false,
        implicitKey: !explicitKey && (simpleKeys || !allNullValues),
        indent: indent + indentStep
      });
      let keyCommentDone = false;
      let chompKeep = false;
      let str = stringify2.stringify(key, ctx, () => keyCommentDone = true, () => chompKeep = true);
      if (!explicitKey && !ctx.inFlow && str.length > 1024) {
        if (simpleKeys)
          throw new Error("With simple keys, single line scalar must not span more than 1024 characters");
        explicitKey = true;
      }
      if (ctx.inFlow) {
        if (allNullValues || value == null) {
          if (keyCommentDone && onComment)
            onComment();
          return str === "" ? "?" : explicitKey ? `? ${str}` : str;
        }
      } else if (allNullValues && !simpleKeys || value == null && explicitKey) {
        str = `? ${str}`;
        if (keyComment && !keyCommentDone) {
          str += stringifyComment.lineComment(str, ctx.indent, commentString(keyComment));
        } else if (chompKeep && onChompKeep)
          onChompKeep();
        return str;
      }
      if (keyCommentDone)
        keyComment = null;
      if (explicitKey) {
        if (keyComment)
          str += stringifyComment.lineComment(str, ctx.indent, commentString(keyComment));
        str = `? ${str}
${indent}:`;
      } else {
        str = `${str}:`;
        if (keyComment)
          str += stringifyComment.lineComment(str, ctx.indent, commentString(keyComment));
      }
      let vsb, vcb, valueComment;
      if (identity.isNode(value)) {
        vsb = !!value.spaceBefore;
        vcb = value.commentBefore;
        valueComment = value.comment;
      } else {
        vsb = false;
        vcb = null;
        valueComment = null;
        if (value && typeof value === "object")
          value = doc.createNode(value);
      }
      ctx.implicitKey = false;
      if (!explicitKey && !keyComment && identity.isScalar(value))
        ctx.indentAtStart = str.length + 1;
      chompKeep = false;
      if (!indentSeq && indentStep.length >= 2 && !ctx.inFlow && !explicitKey && identity.isSeq(value) && !value.flow && !value.tag && !value.anchor) {
        ctx.indent = ctx.indent.substring(2);
      }
      let valueCommentDone = false;
      const valueStr = stringify2.stringify(value, ctx, () => valueCommentDone = true, () => chompKeep = true);
      let ws = " ";
      if (keyComment || vsb || vcb) {
        ws = vsb ? "\n" : "";
        if (vcb) {
          const cs = commentString(vcb);
          ws += `
${stringifyComment.indentComment(cs, ctx.indent)}`;
        }
        if (valueStr === "" && !ctx.inFlow) {
          if (ws === "\n" && valueComment)
            ws = "\n\n";
        } else {
          ws += `
${ctx.indent}`;
        }
      } else if (!explicitKey && identity.isCollection(value)) {
        const vs0 = valueStr[0];
        const nl0 = valueStr.indexOf("\n");
        const hasNewline = nl0 !== -1;
        const flow = ctx.inFlow ?? value.flow ?? value.items.length === 0;
        if (hasNewline || !flow) {
          let hasPropsLine = false;
          if (hasNewline && (vs0 === "&" || vs0 === "!")) {
            let sp0 = valueStr.indexOf(" ");
            if (vs0 === "&" && sp0 !== -1 && sp0 < nl0 && valueStr[sp0 + 1] === "!") {
              sp0 = valueStr.indexOf(" ", sp0 + 1);
            }
            if (sp0 === -1 || nl0 < sp0)
              hasPropsLine = true;
          }
          if (!hasPropsLine)
            ws = `
${ctx.indent}`;
        }
      } else if (valueStr === "" || valueStr[0] === "\n") {
        ws = "";
      }
      str += ws + valueStr;
      if (ctx.inFlow) {
        if (valueCommentDone && onComment)
          onComment();
      } else if (valueComment && !valueCommentDone) {
        str += stringifyComment.lineComment(str, ctx.indent, commentString(valueComment));
      } else if (chompKeep && onChompKeep) {
        onChompKeep();
      }
      return str;
    }
    exports.stringifyPair = stringifyPair;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/log.js
var require_log = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/log.js"(exports) {
    "use strict";
    var node_process = __require("process");
    function debug(logLevel, ...messages) {
      if (logLevel === "debug")
        console.log(...messages);
    }
    function warn(logLevel, warning) {
      if (logLevel === "debug" || logLevel === "warn") {
        if (typeof node_process.emitWarning === "function")
          node_process.emitWarning(warning);
        else
          console.warn(warning);
      }
    }
    exports.debug = debug;
    exports.warn = warn;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/merge.js
var require_merge = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/merge.js"(exports) {
    "use strict";
    var identity = require_identity();
    var Scalar2 = require_Scalar();
    var MERGE_KEY = "<<";
    var merge = {
      identify: (value) => value === MERGE_KEY || typeof value === "symbol" && value.description === MERGE_KEY,
      default: "key",
      tag: "tag:yaml.org,2002:merge",
      test: /^<<$/,
      resolve: () => Object.assign(new Scalar2.Scalar(Symbol(MERGE_KEY)), {
        addToJSMap: addMergeToJSMap
      }),
      stringify: () => MERGE_KEY
    };
    var isMergeKey = (ctx, key) => (merge.identify(key) || identity.isScalar(key) && (!key.type || key.type === Scalar2.Scalar.PLAIN) && merge.identify(key.value)) && ctx?.doc.schema.tags.some((tag) => tag.tag === merge.tag && tag.default);
    function addMergeToJSMap(ctx, map, value) {
      const source = resolveAliasValue(ctx, value);
      if (identity.isSeq(source))
        for (const it of source.items)
          mergeValue(ctx, map, it);
      else if (Array.isArray(source))
        for (const it of source)
          mergeValue(ctx, map, it);
      else
        mergeValue(ctx, map, source);
    }
    function mergeValue(ctx, map, value) {
      const source = resolveAliasValue(ctx, value);
      if (!identity.isMap(source))
        throw new Error("Merge sources must be maps or map aliases");
      const srcMap = source.toJSON(null, ctx, Map);
      for (const [key, value2] of srcMap) {
        if (map instanceof Map) {
          if (!map.has(key))
            map.set(key, value2);
        } else if (map instanceof Set) {
          map.add(key);
        } else if (!Object.prototype.hasOwnProperty.call(map, key)) {
          Object.defineProperty(map, key, {
            value: value2,
            writable: true,
            enumerable: true,
            configurable: true
          });
        }
      }
      return map;
    }
    function resolveAliasValue(ctx, value) {
      return ctx && identity.isAlias(value) ? value.resolve(ctx.doc, ctx) : value;
    }
    exports.addMergeToJSMap = addMergeToJSMap;
    exports.isMergeKey = isMergeKey;
    exports.merge = merge;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/addPairToJSMap.js
var require_addPairToJSMap = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/addPairToJSMap.js"(exports) {
    "use strict";
    var log = require_log();
    var merge = require_merge();
    var stringify2 = require_stringify();
    var identity = require_identity();
    var toJS = require_toJS();
    function addPairToJSMap(ctx, map, { key, value }) {
      if (identity.isNode(key) && key.addToJSMap)
        key.addToJSMap(ctx, map, value);
      else if (merge.isMergeKey(ctx, key))
        merge.addMergeToJSMap(ctx, map, value);
      else {
        const jsKey = toJS.toJS(key, "", ctx);
        if (map instanceof Map) {
          map.set(jsKey, toJS.toJS(value, jsKey, ctx));
        } else if (map instanceof Set) {
          map.add(jsKey);
        } else {
          const stringKey = stringifyKey(key, jsKey, ctx);
          const jsValue = toJS.toJS(value, stringKey, ctx);
          if (stringKey in map)
            Object.defineProperty(map, stringKey, {
              value: jsValue,
              writable: true,
              enumerable: true,
              configurable: true
            });
          else
            map[stringKey] = jsValue;
        }
      }
      return map;
    }
    function stringifyKey(key, jsKey, ctx) {
      if (jsKey === null)
        return "";
      if (typeof jsKey !== "object")
        return String(jsKey);
      if (identity.isNode(key) && ctx?.doc) {
        const strCtx = stringify2.createStringifyContext(ctx.doc, {});
        strCtx.anchors = /* @__PURE__ */ new Set();
        for (const node of ctx.anchors.keys())
          strCtx.anchors.add(node.anchor);
        strCtx.inFlow = true;
        strCtx.inStringifyKey = true;
        const strKey = key.toString(strCtx);
        if (!ctx.mapKeyWarned) {
          let jsonStr = JSON.stringify(strKey);
          if (jsonStr.length > 40)
            jsonStr = jsonStr.substring(0, 36) + '..."';
          log.warn(ctx.doc.options.logLevel, `Keys with collection values will be stringified due to JS Object restrictions: ${jsonStr}. Set mapAsMap: true to use object keys.`);
          ctx.mapKeyWarned = true;
        }
        return strKey;
      }
      return JSON.stringify(jsKey);
    }
    exports.addPairToJSMap = addPairToJSMap;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Pair.js
var require_Pair = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/Pair.js"(exports) {
    "use strict";
    var createNode = require_createNode();
    var stringifyPair = require_stringifyPair();
    var addPairToJSMap = require_addPairToJSMap();
    var identity = require_identity();
    function createPair(key, value, ctx) {
      const k = createNode.createNode(key, void 0, ctx);
      const v = createNode.createNode(value, void 0, ctx);
      return new Pair(k, v);
    }
    var Pair = class _Pair {
      constructor(key, value = null) {
        Object.defineProperty(this, identity.NODE_TYPE, { value: identity.PAIR });
        this.key = key;
        this.value = value;
      }
      clone(schema) {
        let { key, value } = this;
        if (identity.isNode(key))
          key = key.clone(schema);
        if (identity.isNode(value))
          value = value.clone(schema);
        return new _Pair(key, value);
      }
      toJSON(_, ctx) {
        const pair = ctx?.mapAsMap ? /* @__PURE__ */ new Map() : {};
        return addPairToJSMap.addPairToJSMap(ctx, pair, this);
      }
      toString(ctx, onComment, onChompKeep) {
        return ctx?.doc ? stringifyPair.stringifyPair(this, ctx, onComment, onChompKeep) : JSON.stringify(this);
      }
    };
    exports.Pair = Pair;
    exports.createPair = createPair;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyCollection.js
var require_stringifyCollection = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyCollection.js"(exports) {
    "use strict";
    var identity = require_identity();
    var stringify2 = require_stringify();
    var stringifyComment = require_stringifyComment();
    function stringifyCollection(collection, ctx, options) {
      const flow = ctx.inFlow ?? collection.flow;
      const stringify3 = flow ? stringifyFlowCollection : stringifyBlockCollection;
      return stringify3(collection, ctx, options);
    }
    function stringifyBlockCollection({ comment, items }, ctx, { blockItemPrefix, flowChars, itemIndent, onChompKeep, onComment }) {
      const { indent, options: { commentString } } = ctx;
      const itemCtx = Object.assign({}, ctx, { indent: itemIndent, type: null });
      let chompKeep = false;
      const lines = [];
      for (let i = 0; i < items.length; ++i) {
        const item = items[i];
        let comment2 = null;
        if (identity.isNode(item)) {
          if (!chompKeep && item.spaceBefore)
            lines.push("");
          addCommentBefore(ctx, lines, item.commentBefore, chompKeep);
          if (item.comment)
            comment2 = item.comment;
        } else if (identity.isPair(item)) {
          const ik = identity.isNode(item.key) ? item.key : null;
          if (ik) {
            if (!chompKeep && ik.spaceBefore)
              lines.push("");
            addCommentBefore(ctx, lines, ik.commentBefore, chompKeep);
          }
        }
        chompKeep = false;
        let str2 = stringify2.stringify(item, itemCtx, () => comment2 = null, () => chompKeep = true);
        if (comment2)
          str2 += stringifyComment.lineComment(str2, itemIndent, commentString(comment2));
        if (chompKeep && comment2)
          chompKeep = false;
        lines.push(blockItemPrefix + str2);
      }
      let str;
      if (lines.length === 0) {
        str = flowChars.start + flowChars.end;
      } else {
        str = lines[0];
        for (let i = 1; i < lines.length; ++i) {
          const line = lines[i];
          str += line ? `
${indent}${line}` : "\n";
        }
      }
      if (comment) {
        str += "\n" + stringifyComment.indentComment(commentString(comment), indent);
        if (onComment)
          onComment();
      } else if (chompKeep && onChompKeep)
        onChompKeep();
      return str;
    }
    function stringifyFlowCollection({ items }, ctx, { flowChars, itemIndent }) {
      const { indent, indentStep, flowCollectionPadding: fcPadding, options: { commentString } } = ctx;
      itemIndent += indentStep;
      const itemCtx = Object.assign({}, ctx, {
        indent: itemIndent,
        inFlow: true,
        type: null
      });
      let reqNewline = false;
      let linesAtValue = 0;
      const lines = [];
      for (let i = 0; i < items.length; ++i) {
        const item = items[i];
        let comment = null;
        if (identity.isNode(item)) {
          if (item.spaceBefore)
            lines.push("");
          addCommentBefore(ctx, lines, item.commentBefore, false);
          if (item.comment)
            comment = item.comment;
        } else if (identity.isPair(item)) {
          const ik = identity.isNode(item.key) ? item.key : null;
          if (ik) {
            if (ik.spaceBefore)
              lines.push("");
            addCommentBefore(ctx, lines, ik.commentBefore, false);
            if (ik.comment)
              reqNewline = true;
          }
          const iv = identity.isNode(item.value) ? item.value : null;
          if (iv) {
            if (iv.comment)
              comment = iv.comment;
            if (iv.commentBefore)
              reqNewline = true;
          } else if (item.value == null && ik?.comment) {
            comment = ik.comment;
          }
        }
        if (comment)
          reqNewline = true;
        let str = stringify2.stringify(item, itemCtx, () => comment = null);
        reqNewline || (reqNewline = lines.length > linesAtValue || str.includes("\n"));
        if (i < items.length - 1) {
          str += ",";
        } else if (ctx.options.trailingComma) {
          if (ctx.options.lineWidth > 0) {
            reqNewline || (reqNewline = lines.reduce((sum, line) => sum + line.length + 2, 2) + (str.length + 2) > ctx.options.lineWidth);
          }
          if (reqNewline) {
            str += ",";
          }
        }
        if (comment)
          str += stringifyComment.lineComment(str, itemIndent, commentString(comment));
        lines.push(str);
        linesAtValue = lines.length;
      }
      const { start, end } = flowChars;
      if (lines.length === 0) {
        return start + end;
      } else {
        if (!reqNewline) {
          const len = lines.reduce((sum, line) => sum + line.length + 2, 2);
          reqNewline = ctx.options.lineWidth > 0 && len > ctx.options.lineWidth;
        }
        if (reqNewline) {
          let str = start;
          for (const line of lines)
            str += line ? `
${indentStep}${indent}${line}` : "\n";
          return `${str}
${indent}${end}`;
        } else {
          return `${start}${fcPadding}${lines.join(" ")}${fcPadding}${end}`;
        }
      }
    }
    function addCommentBefore({ indent, options: { commentString } }, lines, comment, chompKeep) {
      if (comment && chompKeep)
        comment = comment.replace(/^\n+/, "");
      if (comment) {
        const ic = stringifyComment.indentComment(commentString(comment), indent);
        lines.push(ic.trimStart());
      }
    }
    exports.stringifyCollection = stringifyCollection;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/YAMLMap.js
var require_YAMLMap = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/YAMLMap.js"(exports) {
    "use strict";
    var stringifyCollection = require_stringifyCollection();
    var addPairToJSMap = require_addPairToJSMap();
    var Collection = require_Collection();
    var identity = require_identity();
    var Pair = require_Pair();
    var Scalar2 = require_Scalar();
    function findPair(items, key) {
      const k = identity.isScalar(key) ? key.value : key;
      for (const it of items) {
        if (identity.isPair(it)) {
          if (it.key === key || it.key === k)
            return it;
          if (identity.isScalar(it.key) && it.key.value === k)
            return it;
        }
      }
      return void 0;
    }
    var YAMLMap2 = class extends Collection.Collection {
      static get tagName() {
        return "tag:yaml.org,2002:map";
      }
      constructor(schema) {
        super(identity.MAP, schema);
        this.items = [];
      }
      /**
       * A generic collection parsing method that can be extended
       * to other node classes that inherit from YAMLMap
       */
      static from(schema, obj, ctx) {
        const { keepUndefined, replacer } = ctx;
        const map = new this(schema);
        const add = (key, value) => {
          if (typeof replacer === "function")
            value = replacer.call(obj, key, value);
          else if (Array.isArray(replacer) && !replacer.includes(key))
            return;
          if (value !== void 0 || keepUndefined)
            map.items.push(Pair.createPair(key, value, ctx));
        };
        if (obj instanceof Map) {
          for (const [key, value] of obj)
            add(key, value);
        } else if (obj && typeof obj === "object") {
          for (const key of Object.keys(obj))
            add(key, obj[key]);
        }
        if (typeof schema.sortMapEntries === "function") {
          map.items.sort(schema.sortMapEntries);
        }
        return map;
      }
      /**
       * Adds a value to the collection.
       *
       * @param overwrite - If not set `true`, using a key that is already in the
       *   collection will throw. Otherwise, overwrites the previous value.
       */
      add(pair, overwrite) {
        let _pair;
        if (identity.isPair(pair))
          _pair = pair;
        else if (!pair || typeof pair !== "object" || !("key" in pair)) {
          _pair = new Pair.Pair(pair, pair?.value);
        } else
          _pair = new Pair.Pair(pair.key, pair.value);
        const prev = findPair(this.items, _pair.key);
        const sortEntries = this.schema?.sortMapEntries;
        if (prev) {
          if (!overwrite)
            throw new Error(`Key ${_pair.key} already set`);
          if (identity.isScalar(prev.value) && Scalar2.isScalarValue(_pair.value))
            prev.value.value = _pair.value;
          else
            prev.value = _pair.value;
        } else if (sortEntries) {
          const i = this.items.findIndex((item) => sortEntries(_pair, item) < 0);
          if (i === -1)
            this.items.push(_pair);
          else
            this.items.splice(i, 0, _pair);
        } else {
          this.items.push(_pair);
        }
      }
      delete(key) {
        const it = findPair(this.items, key);
        if (!it)
          return false;
        const del = this.items.splice(this.items.indexOf(it), 1);
        return del.length > 0;
      }
      get(key, keepScalar) {
        const it = findPair(this.items, key);
        const node = it?.value;
        return (!keepScalar && identity.isScalar(node) ? node.value : node) ?? void 0;
      }
      has(key) {
        return !!findPair(this.items, key);
      }
      set(key, value) {
        this.add(new Pair.Pair(key, value), true);
      }
      /**
       * @param ctx - Conversion context, originally set in Document#toJS()
       * @param {Class} Type - If set, forces the returned collection type
       * @returns Instance of Type, Map, or Object
       */
      toJSON(_, ctx, Type) {
        const map = Type ? new Type() : ctx?.mapAsMap ? /* @__PURE__ */ new Map() : {};
        if (ctx?.onCreate)
          ctx.onCreate(map);
        for (const item of this.items)
          addPairToJSMap.addPairToJSMap(ctx, map, item);
        return map;
      }
      toString(ctx, onComment, onChompKeep) {
        if (!ctx)
          return JSON.stringify(this);
        for (const item of this.items) {
          if (!identity.isPair(item))
            throw new Error(`Map items must all be pairs; found ${JSON.stringify(item)} instead`);
        }
        if (!ctx.allNullValues && this.hasAllNullValues(false))
          ctx = Object.assign({}, ctx, { allNullValues: true });
        return stringifyCollection.stringifyCollection(this, ctx, {
          blockItemPrefix: "",
          flowChars: { start: "{", end: "}" },
          itemIndent: ctx.indent || "",
          onChompKeep,
          onComment
        });
      }
    };
    exports.YAMLMap = YAMLMap2;
    exports.findPair = findPair;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/common/map.js
var require_map = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/common/map.js"(exports) {
    "use strict";
    var identity = require_identity();
    var YAMLMap2 = require_YAMLMap();
    var map = {
      collection: "map",
      default: true,
      nodeClass: YAMLMap2.YAMLMap,
      tag: "tag:yaml.org,2002:map",
      resolve(map2, onError) {
        if (!identity.isMap(map2))
          onError("Expected a mapping for this tag");
        return map2;
      },
      createNode: (schema, obj, ctx) => YAMLMap2.YAMLMap.from(schema, obj, ctx)
    };
    exports.map = map;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/YAMLSeq.js
var require_YAMLSeq = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/nodes/YAMLSeq.js"(exports) {
    "use strict";
    var createNode = require_createNode();
    var stringifyCollection = require_stringifyCollection();
    var Collection = require_Collection();
    var identity = require_identity();
    var Scalar2 = require_Scalar();
    var toJS = require_toJS();
    var YAMLSeq2 = class extends Collection.Collection {
      static get tagName() {
        return "tag:yaml.org,2002:seq";
      }
      constructor(schema) {
        super(identity.SEQ, schema);
        this.items = [];
      }
      add(value) {
        this.items.push(value);
      }
      /**
       * Removes a value from the collection.
       *
       * `key` must contain a representation of an integer for this to succeed.
       * It may be wrapped in a `Scalar`.
       *
       * @returns `true` if the item was found and removed.
       */
      delete(key) {
        const idx = asItemIndex(key);
        if (typeof idx !== "number")
          return false;
        const del = this.items.splice(idx, 1);
        return del.length > 0;
      }
      get(key, keepScalar) {
        const idx = asItemIndex(key);
        if (typeof idx !== "number")
          return void 0;
        const it = this.items[idx];
        return !keepScalar && identity.isScalar(it) ? it.value : it;
      }
      /**
       * Checks if the collection includes a value with the key `key`.
       *
       * `key` must contain a representation of an integer for this to succeed.
       * It may be wrapped in a `Scalar`.
       */
      has(key) {
        const idx = asItemIndex(key);
        return typeof idx === "number" && idx < this.items.length;
      }
      /**
       * Sets a value in this collection. For `!!set`, `value` needs to be a
       * boolean to add/remove the item from the set.
       *
       * If `key` does not contain a representation of an integer, this will throw.
       * It may be wrapped in a `Scalar`.
       */
      set(key, value) {
        const idx = asItemIndex(key);
        if (typeof idx !== "number")
          throw new Error(`Expected a valid index, not ${key}.`);
        const prev = this.items[idx];
        if (identity.isScalar(prev) && Scalar2.isScalarValue(value))
          prev.value = value;
        else
          this.items[idx] = value;
      }
      toJSON(_, ctx) {
        const seq = [];
        if (ctx?.onCreate)
          ctx.onCreate(seq);
        let i = 0;
        for (const item of this.items)
          seq.push(toJS.toJS(item, String(i++), ctx));
        return seq;
      }
      toString(ctx, onComment, onChompKeep) {
        if (!ctx)
          return JSON.stringify(this);
        return stringifyCollection.stringifyCollection(this, ctx, {
          blockItemPrefix: "- ",
          flowChars: { start: "[", end: "]" },
          itemIndent: (ctx.indent || "") + "  ",
          onChompKeep,
          onComment
        });
      }
      static from(schema, obj, ctx) {
        const { replacer } = ctx;
        const seq = new this(schema);
        if (obj && Symbol.iterator in Object(obj)) {
          let i = 0;
          for (let it of obj) {
            if (typeof replacer === "function") {
              const key = obj instanceof Set ? it : String(i++);
              it = replacer.call(obj, key, it);
            }
            seq.items.push(createNode.createNode(it, void 0, ctx));
          }
        }
        return seq;
      }
    };
    function asItemIndex(key) {
      let idx = identity.isScalar(key) ? key.value : key;
      if (idx && typeof idx === "string")
        idx = Number(idx);
      return typeof idx === "number" && Number.isInteger(idx) && idx >= 0 ? idx : null;
    }
    exports.YAMLSeq = YAMLSeq2;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/common/seq.js
var require_seq = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/common/seq.js"(exports) {
    "use strict";
    var identity = require_identity();
    var YAMLSeq2 = require_YAMLSeq();
    var seq = {
      collection: "seq",
      default: true,
      nodeClass: YAMLSeq2.YAMLSeq,
      tag: "tag:yaml.org,2002:seq",
      resolve(seq2, onError) {
        if (!identity.isSeq(seq2))
          onError("Expected a sequence for this tag");
        return seq2;
      },
      createNode: (schema, obj, ctx) => YAMLSeq2.YAMLSeq.from(schema, obj, ctx)
    };
    exports.seq = seq;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/common/string.js
var require_string = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/common/string.js"(exports) {
    "use strict";
    var stringifyString = require_stringifyString();
    var string = {
      identify: (value) => typeof value === "string",
      default: true,
      tag: "tag:yaml.org,2002:str",
      resolve: (str) => str,
      stringify(item, ctx, onComment, onChompKeep) {
        ctx = Object.assign({ actualString: true }, ctx);
        return stringifyString.stringifyString(item, ctx, onComment, onChompKeep);
      }
    };
    exports.string = string;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/common/null.js
var require_null = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/common/null.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    var nullTag = {
      identify: (value) => value == null,
      createNode: () => new Scalar2.Scalar(null),
      default: true,
      tag: "tag:yaml.org,2002:null",
      test: /^(?:~|[Nn]ull|NULL)?$/,
      resolve: () => new Scalar2.Scalar(null),
      stringify: ({ source }, ctx) => typeof source === "string" && nullTag.test.test(source) ? source : ctx.options.nullStr
    };
    exports.nullTag = nullTag;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/core/bool.js
var require_bool = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/core/bool.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    var boolTag = {
      identify: (value) => typeof value === "boolean",
      default: true,
      tag: "tag:yaml.org,2002:bool",
      test: /^(?:[Tt]rue|TRUE|[Ff]alse|FALSE)$/,
      resolve: (str) => new Scalar2.Scalar(str[0] === "t" || str[0] === "T"),
      stringify({ source, value }, ctx) {
        if (source && boolTag.test.test(source)) {
          const sv = source[0] === "t" || source[0] === "T";
          if (value === sv)
            return source;
        }
        return value ? ctx.options.trueStr : ctx.options.falseStr;
      }
    };
    exports.boolTag = boolTag;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyNumber.js
var require_stringifyNumber = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyNumber.js"(exports) {
    "use strict";
    function stringifyNumber({ format, minFractionDigits, tag, value }) {
      if (typeof value === "bigint")
        return String(value);
      const num = typeof value === "number" ? value : Number(value);
      if (!isFinite(num))
        return isNaN(num) ? ".nan" : num < 0 ? "-.inf" : ".inf";
      let n = Object.is(value, -0) ? "-0" : JSON.stringify(value);
      if (!format && minFractionDigits && (!tag || tag === "tag:yaml.org,2002:float") && /^-?\d/.test(n) && !n.includes("e")) {
        let i = n.indexOf(".");
        if (i < 0) {
          i = n.length;
          n += ".";
        }
        let d = minFractionDigits - (n.length - i - 1);
        while (d-- > 0)
          n += "0";
      }
      return n;
    }
    exports.stringifyNumber = stringifyNumber;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/core/float.js
var require_float = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/core/float.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    var stringifyNumber = require_stringifyNumber();
    var floatNaN = {
      identify: (value) => typeof value === "number",
      default: true,
      tag: "tag:yaml.org,2002:float",
      test: /^(?:[-+]?\.(?:inf|Inf|INF)|\.nan|\.NaN|\.NAN)$/,
      resolve: (str) => str.slice(-3).toLowerCase() === "nan" ? NaN : str[0] === "-" ? Number.NEGATIVE_INFINITY : Number.POSITIVE_INFINITY,
      stringify: stringifyNumber.stringifyNumber
    };
    var floatExp = {
      identify: (value) => typeof value === "number",
      default: true,
      tag: "tag:yaml.org,2002:float",
      format: "EXP",
      test: /^[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)[eE][-+]?[0-9]+$/,
      resolve: (str) => parseFloat(str),
      stringify(node) {
        const num = Number(node.value);
        return isFinite(num) ? num.toExponential() : stringifyNumber.stringifyNumber(node);
      }
    };
    var float = {
      identify: (value) => typeof value === "number",
      default: true,
      tag: "tag:yaml.org,2002:float",
      test: /^[-+]?(?:\.[0-9]+|[0-9]+\.[0-9]*)$/,
      resolve(str) {
        const node = new Scalar2.Scalar(parseFloat(str));
        const dot = str.indexOf(".");
        if (dot !== -1 && str[str.length - 1] === "0")
          node.minFractionDigits = str.length - dot - 1;
        return node;
      },
      stringify: stringifyNumber.stringifyNumber
    };
    exports.float = float;
    exports.floatExp = floatExp;
    exports.floatNaN = floatNaN;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/core/int.js
var require_int = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/core/int.js"(exports) {
    "use strict";
    var stringifyNumber = require_stringifyNumber();
    var intIdentify = (value) => typeof value === "bigint" || Number.isInteger(value);
    var intResolve = (str, offset, radix, { intAsBigInt }) => intAsBigInt ? BigInt(str) : parseInt(str.substring(offset), radix);
    function intStringify(node, radix, prefix) {
      const { value } = node;
      if (intIdentify(value) && value >= 0)
        return prefix + value.toString(radix);
      return stringifyNumber.stringifyNumber(node);
    }
    var intOct = {
      identify: (value) => intIdentify(value) && value >= 0,
      default: true,
      tag: "tag:yaml.org,2002:int",
      format: "OCT",
      test: /^0o[0-7]+$/,
      resolve: (str, _onError, opt) => intResolve(str, 2, 8, opt),
      stringify: (node) => intStringify(node, 8, "0o")
    };
    var int = {
      identify: intIdentify,
      default: true,
      tag: "tag:yaml.org,2002:int",
      test: /^[-+]?[0-9]+$/,
      resolve: (str, _onError, opt) => intResolve(str, 0, 10, opt),
      stringify: stringifyNumber.stringifyNumber
    };
    var intHex = {
      identify: (value) => intIdentify(value) && value >= 0,
      default: true,
      tag: "tag:yaml.org,2002:int",
      format: "HEX",
      test: /^0x[0-9a-fA-F]+$/,
      resolve: (str, _onError, opt) => intResolve(str, 2, 16, opt),
      stringify: (node) => intStringify(node, 16, "0x")
    };
    exports.int = int;
    exports.intHex = intHex;
    exports.intOct = intOct;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/core/schema.js
var require_schema = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/core/schema.js"(exports) {
    "use strict";
    var map = require_map();
    var _null = require_null();
    var seq = require_seq();
    var string = require_string();
    var bool = require_bool();
    var float = require_float();
    var int = require_int();
    var schema = [
      map.map,
      seq.seq,
      string.string,
      _null.nullTag,
      bool.boolTag,
      int.intOct,
      int.int,
      int.intHex,
      float.floatNaN,
      float.floatExp,
      float.float
    ];
    exports.schema = schema;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/json/schema.js
var require_schema2 = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/json/schema.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    var map = require_map();
    var seq = require_seq();
    function intIdentify(value) {
      return typeof value === "bigint" || Number.isInteger(value);
    }
    var stringifyJSON = ({ value }) => JSON.stringify(value);
    var jsonScalars = [
      {
        identify: (value) => typeof value === "string",
        default: true,
        tag: "tag:yaml.org,2002:str",
        resolve: (str) => str,
        stringify: stringifyJSON
      },
      {
        identify: (value) => value == null,
        createNode: () => new Scalar2.Scalar(null),
        default: true,
        tag: "tag:yaml.org,2002:null",
        test: /^null$/,
        resolve: () => null,
        stringify: stringifyJSON
      },
      {
        identify: (value) => typeof value === "boolean",
        default: true,
        tag: "tag:yaml.org,2002:bool",
        test: /^true$|^false$/,
        resolve: (str) => str === "true",
        stringify: stringifyJSON
      },
      {
        identify: intIdentify,
        default: true,
        tag: "tag:yaml.org,2002:int",
        test: /^-?(?:0|[1-9][0-9]*)$/,
        resolve: (str, _onError, { intAsBigInt }) => intAsBigInt ? BigInt(str) : parseInt(str, 10),
        stringify: ({ value }) => intIdentify(value) ? value.toString() : JSON.stringify(value)
      },
      {
        identify: (value) => typeof value === "number",
        default: true,
        tag: "tag:yaml.org,2002:float",
        test: /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]*)?(?:[eE][-+]?[0-9]+)?$/,
        resolve: (str) => parseFloat(str),
        stringify: stringifyJSON
      }
    ];
    var jsonError = {
      default: true,
      tag: "",
      test: /^/,
      resolve(str, onError) {
        onError(`Unresolved plain scalar ${JSON.stringify(str)}`);
        return str;
      }
    };
    var schema = [map.map, seq.seq].concat(jsonScalars, jsonError);
    exports.schema = schema;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/binary.js
var require_binary = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/binary.js"(exports) {
    "use strict";
    var node_buffer = __require("buffer");
    var Scalar2 = require_Scalar();
    var stringifyString = require_stringifyString();
    var binary = {
      identify: (value) => value instanceof Uint8Array,
      // Buffer inherits from Uint8Array
      default: false,
      tag: "tag:yaml.org,2002:binary",
      /**
       * Returns a Buffer in node and an Uint8Array in browsers
       *
       * To use the resulting buffer as an image, you'll want to do something like:
       *
       *   const blob = new Blob([buffer], { type: 'image/jpeg' })
       *   document.querySelector('#photo').src = URL.createObjectURL(blob)
       */
      resolve(src, onError) {
        if (typeof node_buffer.Buffer === "function") {
          return node_buffer.Buffer.from(src, "base64");
        } else if (typeof atob === "function") {
          const str = atob(src.replace(/[\n\r]/g, ""));
          const buffer = new Uint8Array(str.length);
          for (let i = 0; i < str.length; ++i)
            buffer[i] = str.charCodeAt(i);
          return buffer;
        } else {
          onError("This environment does not support reading binary tags; either Buffer or atob is required");
          return src;
        }
      },
      stringify({ comment, type, value }, ctx, onComment, onChompKeep) {
        if (!value)
          return "";
        const buf = value;
        let str;
        if (typeof node_buffer.Buffer === "function") {
          str = buf instanceof node_buffer.Buffer ? buf.toString("base64") : node_buffer.Buffer.from(buf.buffer).toString("base64");
        } else if (typeof btoa === "function") {
          let s = "";
          for (let i = 0; i < buf.length; ++i)
            s += String.fromCharCode(buf[i]);
          str = btoa(s);
        } else {
          throw new Error("This environment does not support writing binary tags; either Buffer or btoa is required");
        }
        type ?? (type = Scalar2.Scalar.BLOCK_LITERAL);
        if (type !== Scalar2.Scalar.QUOTE_DOUBLE) {
          const lineWidth = Math.max(ctx.options.lineWidth - ctx.indent.length, ctx.options.minContentWidth);
          const n = Math.ceil(str.length / lineWidth);
          const lines = new Array(n);
          for (let i = 0, o = 0; i < n; ++i, o += lineWidth) {
            lines[i] = str.substr(o, lineWidth);
          }
          str = lines.join(type === Scalar2.Scalar.BLOCK_LITERAL ? "\n" : " ");
        }
        return stringifyString.stringifyString({ comment, type, value: str }, ctx, onComment, onChompKeep);
      }
    };
    exports.binary = binary;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/pairs.js
var require_pairs = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/pairs.js"(exports) {
    "use strict";
    var identity = require_identity();
    var Pair = require_Pair();
    var Scalar2 = require_Scalar();
    var YAMLSeq2 = require_YAMLSeq();
    function resolvePairs(seq, onError) {
      if (identity.isSeq(seq)) {
        for (let i = 0; i < seq.items.length; ++i) {
          let item = seq.items[i];
          if (identity.isPair(item))
            continue;
          else if (identity.isMap(item)) {
            if (item.items.length > 1)
              onError("Each pair must have its own sequence indicator");
            const pair = item.items[0] || new Pair.Pair(new Scalar2.Scalar(null));
            if (item.commentBefore)
              pair.key.commentBefore = pair.key.commentBefore ? `${item.commentBefore}
${pair.key.commentBefore}` : item.commentBefore;
            if (item.comment) {
              const cn = pair.value ?? pair.key;
              cn.comment = cn.comment ? `${item.comment}
${cn.comment}` : item.comment;
            }
            item = pair;
          }
          seq.items[i] = identity.isPair(item) ? item : new Pair.Pair(item);
        }
      } else
        onError("Expected a sequence for this tag");
      return seq;
    }
    function createPairs(schema, iterable, ctx) {
      const { replacer } = ctx;
      const pairs2 = new YAMLSeq2.YAMLSeq(schema);
      pairs2.tag = "tag:yaml.org,2002:pairs";
      let i = 0;
      if (iterable && Symbol.iterator in Object(iterable))
        for (let it of iterable) {
          if (typeof replacer === "function")
            it = replacer.call(iterable, String(i++), it);
          let key, value;
          if (Array.isArray(it)) {
            if (it.length === 2) {
              key = it[0];
              value = it[1];
            } else
              throw new TypeError(`Expected [key, value] tuple: ${it}`);
          } else if (it && it instanceof Object) {
            const keys = Object.keys(it);
            if (keys.length === 1) {
              key = keys[0];
              value = it[key];
            } else {
              throw new TypeError(`Expected tuple with one key, not ${keys.length} keys`);
            }
          } else {
            key = it;
          }
          pairs2.items.push(Pair.createPair(key, value, ctx));
        }
      return pairs2;
    }
    var pairs = {
      collection: "seq",
      default: false,
      tag: "tag:yaml.org,2002:pairs",
      resolve: resolvePairs,
      createNode: createPairs
    };
    exports.createPairs = createPairs;
    exports.pairs = pairs;
    exports.resolvePairs = resolvePairs;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/omap.js
var require_omap = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/omap.js"(exports) {
    "use strict";
    var identity = require_identity();
    var toJS = require_toJS();
    var YAMLMap2 = require_YAMLMap();
    var YAMLSeq2 = require_YAMLSeq();
    var pairs = require_pairs();
    var YAMLOMap = class _YAMLOMap extends YAMLSeq2.YAMLSeq {
      constructor() {
        super();
        this.add = YAMLMap2.YAMLMap.prototype.add.bind(this);
        this.delete = YAMLMap2.YAMLMap.prototype.delete.bind(this);
        this.get = YAMLMap2.YAMLMap.prototype.get.bind(this);
        this.has = YAMLMap2.YAMLMap.prototype.has.bind(this);
        this.set = YAMLMap2.YAMLMap.prototype.set.bind(this);
        this.tag = _YAMLOMap.tag;
      }
      /**
       * If `ctx` is given, the return type is actually `Map<unknown, unknown>`,
       * but TypeScript won't allow widening the signature of a child method.
       */
      toJSON(_, ctx) {
        if (!ctx)
          return super.toJSON(_);
        const map = /* @__PURE__ */ new Map();
        if (ctx?.onCreate)
          ctx.onCreate(map);
        for (const pair of this.items) {
          let key, value;
          if (identity.isPair(pair)) {
            key = toJS.toJS(pair.key, "", ctx);
            value = toJS.toJS(pair.value, key, ctx);
          } else {
            key = toJS.toJS(pair, "", ctx);
          }
          if (map.has(key))
            throw new Error("Ordered maps must not include duplicate keys");
          map.set(key, value);
        }
        return map;
      }
      static from(schema, iterable, ctx) {
        const pairs$1 = pairs.createPairs(schema, iterable, ctx);
        const omap2 = new this();
        omap2.items = pairs$1.items;
        return omap2;
      }
    };
    YAMLOMap.tag = "tag:yaml.org,2002:omap";
    var omap = {
      collection: "seq",
      identify: (value) => value instanceof Map,
      nodeClass: YAMLOMap,
      default: false,
      tag: "tag:yaml.org,2002:omap",
      resolve(seq, onError) {
        const pairs$1 = pairs.resolvePairs(seq, onError);
        const seenKeys = [];
        for (const { key } of pairs$1.items) {
          if (identity.isScalar(key)) {
            if (seenKeys.includes(key.value)) {
              onError(`Ordered maps must not include duplicate keys: ${key.value}`);
            } else {
              seenKeys.push(key.value);
            }
          }
        }
        return Object.assign(new YAMLOMap(), pairs$1);
      },
      createNode: (schema, iterable, ctx) => YAMLOMap.from(schema, iterable, ctx)
    };
    exports.YAMLOMap = YAMLOMap;
    exports.omap = omap;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/bool.js
var require_bool2 = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/bool.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    function boolStringify({ value, source }, ctx) {
      const boolObj = value ? trueTag : falseTag;
      if (source && boolObj.test.test(source))
        return source;
      return value ? ctx.options.trueStr : ctx.options.falseStr;
    }
    var trueTag = {
      identify: (value) => value === true,
      default: true,
      tag: "tag:yaml.org,2002:bool",
      test: /^(?:Y|y|[Yy]es|YES|[Tt]rue|TRUE|[Oo]n|ON)$/,
      resolve: () => new Scalar2.Scalar(true),
      stringify: boolStringify
    };
    var falseTag = {
      identify: (value) => value === false,
      default: true,
      tag: "tag:yaml.org,2002:bool",
      test: /^(?:N|n|[Nn]o|NO|[Ff]alse|FALSE|[Oo]ff|OFF)$/,
      resolve: () => new Scalar2.Scalar(false),
      stringify: boolStringify
    };
    exports.falseTag = falseTag;
    exports.trueTag = trueTag;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/float.js
var require_float2 = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/float.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    var stringifyNumber = require_stringifyNumber();
    var floatNaN = {
      identify: (value) => typeof value === "number",
      default: true,
      tag: "tag:yaml.org,2002:float",
      test: /^(?:[-+]?\.(?:inf|Inf|INF)|\.nan|\.NaN|\.NAN)$/,
      resolve: (str) => str.slice(-3).toLowerCase() === "nan" ? NaN : str[0] === "-" ? Number.NEGATIVE_INFINITY : Number.POSITIVE_INFINITY,
      stringify: stringifyNumber.stringifyNumber
    };
    var floatExp = {
      identify: (value) => typeof value === "number",
      default: true,
      tag: "tag:yaml.org,2002:float",
      format: "EXP",
      test: /^[-+]?(?:[0-9][0-9_]*)?(?:\.[0-9_]*)?[eE][-+]?[0-9]+$/,
      resolve: (str) => parseFloat(str.replace(/_/g, "")),
      stringify(node) {
        const num = Number(node.value);
        return isFinite(num) ? num.toExponential() : stringifyNumber.stringifyNumber(node);
      }
    };
    var float = {
      identify: (value) => typeof value === "number",
      default: true,
      tag: "tag:yaml.org,2002:float",
      test: /^[-+]?(?:[0-9][0-9_]*)?\.[0-9_]*$/,
      resolve(str) {
        const node = new Scalar2.Scalar(parseFloat(str.replace(/_/g, "")));
        const dot = str.indexOf(".");
        if (dot !== -1) {
          const f = str.substring(dot + 1).replace(/_/g, "");
          if (f[f.length - 1] === "0")
            node.minFractionDigits = f.length;
        }
        return node;
      },
      stringify: stringifyNumber.stringifyNumber
    };
    exports.float = float;
    exports.floatExp = floatExp;
    exports.floatNaN = floatNaN;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/int.js
var require_int2 = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/int.js"(exports) {
    "use strict";
    var stringifyNumber = require_stringifyNumber();
    var intIdentify = (value) => typeof value === "bigint" || Number.isInteger(value);
    function intResolve(str, offset, radix, { intAsBigInt }) {
      const sign = str[0];
      if (sign === "-" || sign === "+")
        offset += 1;
      str = str.substring(offset).replace(/_/g, "");
      if (intAsBigInt) {
        switch (radix) {
          case 2:
            str = `0b${str}`;
            break;
          case 8:
            str = `0o${str}`;
            break;
          case 16:
            str = `0x${str}`;
            break;
        }
        const n2 = BigInt(str);
        return sign === "-" ? BigInt(-1) * n2 : n2;
      }
      const n = parseInt(str, radix);
      return sign === "-" ? -1 * n : n;
    }
    function intStringify(node, radix, prefix) {
      const { value } = node;
      if (intIdentify(value)) {
        const str = value.toString(radix);
        return value < 0 ? "-" + prefix + str.substr(1) : prefix + str;
      }
      return stringifyNumber.stringifyNumber(node);
    }
    var intBin = {
      identify: intIdentify,
      default: true,
      tag: "tag:yaml.org,2002:int",
      format: "BIN",
      test: /^[-+]?0b[0-1_]+$/,
      resolve: (str, _onError, opt) => intResolve(str, 2, 2, opt),
      stringify: (node) => intStringify(node, 2, "0b")
    };
    var intOct = {
      identify: intIdentify,
      default: true,
      tag: "tag:yaml.org,2002:int",
      format: "OCT",
      test: /^[-+]?0[0-7_]+$/,
      resolve: (str, _onError, opt) => intResolve(str, 1, 8, opt),
      stringify: (node) => intStringify(node, 8, "0")
    };
    var int = {
      identify: intIdentify,
      default: true,
      tag: "tag:yaml.org,2002:int",
      test: /^[-+]?[0-9][0-9_]*$/,
      resolve: (str, _onError, opt) => intResolve(str, 0, 10, opt),
      stringify: stringifyNumber.stringifyNumber
    };
    var intHex = {
      identify: intIdentify,
      default: true,
      tag: "tag:yaml.org,2002:int",
      format: "HEX",
      test: /^[-+]?0x[0-9a-fA-F_]+$/,
      resolve: (str, _onError, opt) => intResolve(str, 2, 16, opt),
      stringify: (node) => intStringify(node, 16, "0x")
    };
    exports.int = int;
    exports.intBin = intBin;
    exports.intHex = intHex;
    exports.intOct = intOct;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/set.js
var require_set = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/set.js"(exports) {
    "use strict";
    var identity = require_identity();
    var Pair = require_Pair();
    var YAMLMap2 = require_YAMLMap();
    var YAMLSet = class _YAMLSet extends YAMLMap2.YAMLMap {
      constructor(schema) {
        super(schema);
        this.tag = _YAMLSet.tag;
      }
      add(key) {
        let pair;
        if (identity.isPair(key))
          pair = key;
        else if (key && typeof key === "object" && "key" in key && "value" in key && key.value === null)
          pair = new Pair.Pair(key.key, null);
        else
          pair = new Pair.Pair(key, null);
        const prev = YAMLMap2.findPair(this.items, pair.key);
        if (!prev)
          this.items.push(pair);
      }
      /**
       * If `keepPair` is `true`, returns the Pair matching `key`.
       * Otherwise, returns the value of that Pair's key.
       */
      get(key, keepPair) {
        const pair = YAMLMap2.findPair(this.items, key);
        return !keepPair && identity.isPair(pair) ? identity.isScalar(pair.key) ? pair.key.value : pair.key : pair;
      }
      set(key, value) {
        if (typeof value !== "boolean")
          throw new Error(`Expected boolean value for set(key, value) in a YAML set, not ${typeof value}`);
        const prev = YAMLMap2.findPair(this.items, key);
        if (prev && !value) {
          this.items.splice(this.items.indexOf(prev), 1);
        } else if (!prev && value) {
          this.items.push(new Pair.Pair(key));
        }
      }
      toJSON(_, ctx) {
        return super.toJSON(_, ctx, Set);
      }
      toString(ctx, onComment, onChompKeep) {
        if (!ctx)
          return JSON.stringify(this);
        if (this.hasAllNullValues(true))
          return super.toString(Object.assign({}, ctx, { allNullValues: true }), onComment, onChompKeep);
        else
          throw new Error("Set items must all have null values");
      }
      static from(schema, iterable, ctx) {
        const { replacer } = ctx;
        const set2 = new this(schema);
        if (iterable && Symbol.iterator in Object(iterable))
          for (let value of iterable) {
            if (typeof replacer === "function")
              value = replacer.call(iterable, value, value);
            set2.items.push(Pair.createPair(value, null, ctx));
          }
        return set2;
      }
    };
    YAMLSet.tag = "tag:yaml.org,2002:set";
    var set = {
      collection: "map",
      identify: (value) => value instanceof Set,
      nodeClass: YAMLSet,
      default: false,
      tag: "tag:yaml.org,2002:set",
      createNode: (schema, iterable, ctx) => YAMLSet.from(schema, iterable, ctx),
      resolve(map, onError) {
        if (identity.isMap(map)) {
          if (map.hasAllNullValues(true))
            return Object.assign(new YAMLSet(), map);
          else
            onError("Set items must all have null values");
        } else
          onError("Expected a mapping for this tag");
        return map;
      }
    };
    exports.YAMLSet = YAMLSet;
    exports.set = set;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/timestamp.js
var require_timestamp = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/timestamp.js"(exports) {
    "use strict";
    var stringifyNumber = require_stringifyNumber();
    function parseSexagesimal(str, asBigInt) {
      const sign = str[0];
      const parts = sign === "-" || sign === "+" ? str.substring(1) : str;
      const num = (n) => asBigInt ? BigInt(n) : Number(n);
      const res = parts.replace(/_/g, "").split(":").reduce((res2, p) => res2 * num(60) + num(p), num(0));
      return sign === "-" ? num(-1) * res : res;
    }
    function stringifySexagesimal(node) {
      let { value } = node;
      let num = (n) => n;
      if (typeof value === "bigint")
        num = (n) => BigInt(n);
      else if (isNaN(value) || !isFinite(value))
        return stringifyNumber.stringifyNumber(node);
      let sign = "";
      if (value < 0) {
        sign = "-";
        value *= num(-1);
      }
      const _60 = num(60);
      const parts = [value % _60];
      if (value < 60) {
        parts.unshift(0);
      } else {
        value = (value - parts[0]) / _60;
        parts.unshift(value % _60);
        if (value >= 60) {
          value = (value - parts[0]) / _60;
          parts.unshift(value);
        }
      }
      return sign + parts.map((n) => String(n).padStart(2, "0")).join(":").replace(/000000\d*$/, "");
    }
    var intTime = {
      identify: (value) => typeof value === "bigint" || Number.isInteger(value),
      default: true,
      tag: "tag:yaml.org,2002:int",
      format: "TIME",
      test: /^[-+]?[0-9][0-9_]*(?::[0-5]?[0-9])+$/,
      resolve: (str, _onError, { intAsBigInt }) => parseSexagesimal(str, intAsBigInt),
      stringify: stringifySexagesimal
    };
    var floatTime = {
      identify: (value) => typeof value === "number",
      default: true,
      tag: "tag:yaml.org,2002:float",
      format: "TIME",
      test: /^[-+]?[0-9][0-9_]*(?::[0-5]?[0-9])+\.[0-9_]*$/,
      resolve: (str) => parseSexagesimal(str, false),
      stringify: stringifySexagesimal
    };
    var timestamp = {
      identify: (value) => value instanceof Date,
      default: true,
      tag: "tag:yaml.org,2002:timestamp",
      // If the time zone is omitted, the timestamp is assumed to be specified in UTC. The time part
      // may be omitted altogether, resulting in a date format. In such a case, the time part is
      // assumed to be 00:00:00Z (start of day, UTC).
      test: RegExp("^([0-9]{4})-([0-9]{1,2})-([0-9]{1,2})(?:(?:t|T|[ \\t]+)([0-9]{1,2}):([0-9]{1,2}):([0-9]{1,2}(\\.[0-9]+)?)(?:[ \\t]*(Z|[-+][012]?[0-9](?::[0-9]{2})?))?)?$"),
      resolve(str) {
        const match = str.match(timestamp.test);
        if (!match)
          throw new Error("!!timestamp expects a date, starting with yyyy-mm-dd");
        const [, year, month, day, hour, minute, second] = match.map(Number);
        const millisec = match[7] ? Number((match[7] + "00").substr(1, 3)) : 0;
        let date = Date.UTC(year, month - 1, day, hour || 0, minute || 0, second || 0, millisec);
        const tz = match[8];
        if (tz && tz !== "Z") {
          let d = parseSexagesimal(tz, false);
          if (Math.abs(d) < 30)
            d *= 60;
          date -= 6e4 * d;
        }
        return new Date(date);
      },
      stringify: ({ value }) => value?.toISOString().replace(/(T00:00:00)?\.000Z$/, "") ?? ""
    };
    exports.floatTime = floatTime;
    exports.intTime = intTime;
    exports.timestamp = timestamp;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/schema.js
var require_schema3 = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/yaml-1.1/schema.js"(exports) {
    "use strict";
    var map = require_map();
    var _null = require_null();
    var seq = require_seq();
    var string = require_string();
    var binary = require_binary();
    var bool = require_bool2();
    var float = require_float2();
    var int = require_int2();
    var merge = require_merge();
    var omap = require_omap();
    var pairs = require_pairs();
    var set = require_set();
    var timestamp = require_timestamp();
    var schema = [
      map.map,
      seq.seq,
      string.string,
      _null.nullTag,
      bool.trueTag,
      bool.falseTag,
      int.intBin,
      int.intOct,
      int.int,
      int.intHex,
      float.floatNaN,
      float.floatExp,
      float.float,
      binary.binary,
      merge.merge,
      omap.omap,
      pairs.pairs,
      set.set,
      timestamp.intTime,
      timestamp.floatTime,
      timestamp.timestamp
    ];
    exports.schema = schema;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/tags.js
var require_tags = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/tags.js"(exports) {
    "use strict";
    var map = require_map();
    var _null = require_null();
    var seq = require_seq();
    var string = require_string();
    var bool = require_bool();
    var float = require_float();
    var int = require_int();
    var schema = require_schema();
    var schema$1 = require_schema2();
    var binary = require_binary();
    var merge = require_merge();
    var omap = require_omap();
    var pairs = require_pairs();
    var schema$2 = require_schema3();
    var set = require_set();
    var timestamp = require_timestamp();
    var schemas = /* @__PURE__ */ new Map([
      ["core", schema.schema],
      ["failsafe", [map.map, seq.seq, string.string]],
      ["json", schema$1.schema],
      ["yaml11", schema$2.schema],
      ["yaml-1.1", schema$2.schema]
    ]);
    var tagsByName = {
      binary: binary.binary,
      bool: bool.boolTag,
      float: float.float,
      floatExp: float.floatExp,
      floatNaN: float.floatNaN,
      floatTime: timestamp.floatTime,
      int: int.int,
      intHex: int.intHex,
      intOct: int.intOct,
      intTime: timestamp.intTime,
      map: map.map,
      merge: merge.merge,
      null: _null.nullTag,
      omap: omap.omap,
      pairs: pairs.pairs,
      seq: seq.seq,
      set: set.set,
      timestamp: timestamp.timestamp
    };
    var coreKnownTags = {
      "tag:yaml.org,2002:binary": binary.binary,
      "tag:yaml.org,2002:merge": merge.merge,
      "tag:yaml.org,2002:omap": omap.omap,
      "tag:yaml.org,2002:pairs": pairs.pairs,
      "tag:yaml.org,2002:set": set.set,
      "tag:yaml.org,2002:timestamp": timestamp.timestamp
    };
    function getTags(customTags, schemaName, addMergeTag) {
      const schemaTags = schemas.get(schemaName);
      if (schemaTags && !customTags) {
        return addMergeTag && !schemaTags.includes(merge.merge) ? schemaTags.concat(merge.merge) : schemaTags.slice();
      }
      let tags = schemaTags;
      if (!tags) {
        if (Array.isArray(customTags))
          tags = [];
        else {
          const keys = Array.from(schemas.keys()).filter((key) => key !== "yaml11").map((key) => JSON.stringify(key)).join(", ");
          throw new Error(`Unknown schema "${schemaName}"; use one of ${keys} or define customTags array`);
        }
      }
      if (Array.isArray(customTags)) {
        for (const tag of customTags)
          tags = tags.concat(tag);
      } else if (typeof customTags === "function") {
        tags = customTags(tags.slice());
      }
      if (addMergeTag)
        tags = tags.concat(merge.merge);
      return tags.reduce((tags2, tag) => {
        const tagObj = typeof tag === "string" ? tagsByName[tag] : tag;
        if (!tagObj) {
          const tagName = JSON.stringify(tag);
          const keys = Object.keys(tagsByName).map((key) => JSON.stringify(key)).join(", ");
          throw new Error(`Unknown custom tag ${tagName}; use one of ${keys}`);
        }
        if (!tags2.includes(tagObj))
          tags2.push(tagObj);
        return tags2;
      }, []);
    }
    exports.coreKnownTags = coreKnownTags;
    exports.getTags = getTags;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/Schema.js
var require_Schema = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/schema/Schema.js"(exports) {
    "use strict";
    var identity = require_identity();
    var map = require_map();
    var seq = require_seq();
    var string = require_string();
    var tags = require_tags();
    var sortMapEntriesByKey = (a, b) => a.key < b.key ? -1 : a.key > b.key ? 1 : 0;
    var Schema = class _Schema {
      constructor({ compat, customTags, merge, resolveKnownTags, schema, sortMapEntries, toStringDefaults }) {
        this.compat = Array.isArray(compat) ? tags.getTags(compat, "compat") : compat ? tags.getTags(null, compat) : null;
        this.name = typeof schema === "string" && schema || "core";
        this.knownTags = resolveKnownTags ? tags.coreKnownTags : {};
        this.tags = tags.getTags(customTags, this.name, merge);
        this.toStringOptions = toStringDefaults ?? null;
        Object.defineProperty(this, identity.MAP, { value: map.map });
        Object.defineProperty(this, identity.SCALAR, { value: string.string });
        Object.defineProperty(this, identity.SEQ, { value: seq.seq });
        this.sortMapEntries = typeof sortMapEntries === "function" ? sortMapEntries : sortMapEntries === true ? sortMapEntriesByKey : null;
      }
      clone() {
        const copy = Object.create(_Schema.prototype, Object.getOwnPropertyDescriptors(this));
        copy.tags = this.tags.slice();
        return copy;
      }
    };
    exports.Schema = Schema;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyDocument.js
var require_stringifyDocument = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/stringify/stringifyDocument.js"(exports) {
    "use strict";
    var identity = require_identity();
    var stringify2 = require_stringify();
    var stringifyComment = require_stringifyComment();
    function stringifyDocument(doc, options) {
      const lines = [];
      let hasDirectives = options.directives === true;
      if (options.directives !== false && doc.directives) {
        const dir = doc.directives.toString(doc);
        if (dir) {
          lines.push(dir);
          hasDirectives = true;
        } else if (doc.directives.docStart)
          hasDirectives = true;
      }
      if (hasDirectives)
        lines.push("---");
      const ctx = stringify2.createStringifyContext(doc, options);
      const { commentString } = ctx.options;
      if (doc.commentBefore) {
        if (lines.length !== 1)
          lines.unshift("");
        const cs = commentString(doc.commentBefore);
        lines.unshift(stringifyComment.indentComment(cs, ""));
      }
      let chompKeep = false;
      let contentComment = null;
      if (doc.contents) {
        if (identity.isNode(doc.contents)) {
          if (doc.contents.spaceBefore && hasDirectives)
            lines.push("");
          if (doc.contents.commentBefore) {
            const cs = commentString(doc.contents.commentBefore);
            lines.push(stringifyComment.indentComment(cs, ""));
          }
          ctx.forceBlockIndent = !!doc.comment;
          contentComment = doc.contents.comment;
        }
        const onChompKeep = contentComment ? void 0 : () => chompKeep = true;
        let body = stringify2.stringify(doc.contents, ctx, () => contentComment = null, onChompKeep);
        if (contentComment)
          body += stringifyComment.lineComment(body, "", commentString(contentComment));
        if ((body[0] === "|" || body[0] === ">") && lines[lines.length - 1] === "---") {
          lines[lines.length - 1] = `--- ${body}`;
        } else
          lines.push(body);
      } else {
        lines.push(stringify2.stringify(doc.contents, ctx));
      }
      if (doc.directives?.docEnd) {
        if (doc.comment) {
          const cs = commentString(doc.comment);
          if (cs.includes("\n")) {
            lines.push("...");
            lines.push(stringifyComment.indentComment(cs, ""));
          } else {
            lines.push(`... ${cs}`);
          }
        } else {
          lines.push("...");
        }
      } else {
        let dc = doc.comment;
        if (dc && chompKeep)
          dc = dc.replace(/^\n+/, "");
        if (dc) {
          if ((!chompKeep || contentComment) && lines[lines.length - 1] !== "")
            lines.push("");
          lines.push(stringifyComment.indentComment(commentString(dc), ""));
        }
      }
      return lines.join("\n") + "\n";
    }
    exports.stringifyDocument = stringifyDocument;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/Document.js
var require_Document = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/doc/Document.js"(exports) {
    "use strict";
    var Alias = require_Alias();
    var Collection = require_Collection();
    var identity = require_identity();
    var Pair = require_Pair();
    var toJS = require_toJS();
    var Schema = require_Schema();
    var stringifyDocument = require_stringifyDocument();
    var anchors = require_anchors();
    var applyReviver = require_applyReviver();
    var createNode = require_createNode();
    var directives = require_directives();
    var Document = class _Document {
      constructor(value, replacer, options) {
        this.commentBefore = null;
        this.comment = null;
        this.errors = [];
        this.warnings = [];
        Object.defineProperty(this, identity.NODE_TYPE, { value: identity.DOC });
        let _replacer = null;
        if (typeof replacer === "function" || Array.isArray(replacer)) {
          _replacer = replacer;
        } else if (options === void 0 && replacer) {
          options = replacer;
          replacer = void 0;
        }
        const opt = Object.assign({
          intAsBigInt: false,
          keepSourceTokens: false,
          logLevel: "warn",
          prettyErrors: true,
          strict: true,
          stringKeys: false,
          uniqueKeys: true,
          version: "1.2"
        }, options);
        this.options = opt;
        let { version } = opt;
        if (options?._directives) {
          this.directives = options._directives.atDocument();
          if (this.directives.yaml.explicit)
            version = this.directives.yaml.version;
        } else
          this.directives = new directives.Directives({ version });
        this.setSchema(version, options);
        this.contents = value === void 0 ? null : this.createNode(value, _replacer, options);
      }
      /**
       * Create a deep copy of this Document and its contents.
       *
       * Custom Node values that inherit from `Object` still refer to their original instances.
       */
      clone() {
        const copy = Object.create(_Document.prototype, {
          [identity.NODE_TYPE]: { value: identity.DOC }
        });
        copy.commentBefore = this.commentBefore;
        copy.comment = this.comment;
        copy.errors = this.errors.slice();
        copy.warnings = this.warnings.slice();
        copy.options = Object.assign({}, this.options);
        if (this.directives)
          copy.directives = this.directives.clone();
        copy.schema = this.schema.clone();
        copy.contents = identity.isNode(this.contents) ? this.contents.clone(copy.schema) : this.contents;
        if (this.range)
          copy.range = this.range.slice();
        return copy;
      }
      /** Adds a value to the document. */
      add(value) {
        if (assertCollection(this.contents))
          this.contents.add(value);
      }
      /** Adds a value to the document. */
      addIn(path13, value) {
        if (assertCollection(this.contents))
          this.contents.addIn(path13, value);
      }
      /**
       * Create a new `Alias` node, ensuring that the target `node` has the required anchor.
       *
       * If `node` already has an anchor, `name` is ignored.
       * Otherwise, the `node.anchor` value will be set to `name`,
       * or if an anchor with that name is already present in the document,
       * `name` will be used as a prefix for a new unique anchor.
       * If `name` is undefined, the generated anchor will use 'a' as a prefix.
       */
      createAlias(node, name) {
        if (!node.anchor) {
          const prev = anchors.anchorNames(this);
          node.anchor = // eslint-disable-next-line @typescript-eslint/prefer-nullish-coalescing
          !name || prev.has(name) ? anchors.findNewAnchor(name || "a", prev) : name;
        }
        return new Alias.Alias(node.anchor);
      }
      createNode(value, replacer, options) {
        let _replacer = void 0;
        if (typeof replacer === "function") {
          value = replacer.call({ "": value }, "", value);
          _replacer = replacer;
        } else if (Array.isArray(replacer)) {
          const keyToStr = (v) => typeof v === "number" || v instanceof String || v instanceof Number;
          const asStr = replacer.filter(keyToStr).map(String);
          if (asStr.length > 0)
            replacer = replacer.concat(asStr);
          _replacer = replacer;
        } else if (options === void 0 && replacer) {
          options = replacer;
          replacer = void 0;
        }
        const { aliasDuplicateObjects, anchorPrefix, flow, keepUndefined, onTagObj, tag } = options ?? {};
        const { onAnchor, setAnchors, sourceObjects } = anchors.createNodeAnchors(
          this,
          // eslint-disable-next-line @typescript-eslint/prefer-nullish-coalescing
          anchorPrefix || "a"
        );
        const ctx = {
          aliasDuplicateObjects: aliasDuplicateObjects ?? true,
          keepUndefined: keepUndefined ?? false,
          onAnchor,
          onTagObj,
          replacer: _replacer,
          schema: this.schema,
          sourceObjects
        };
        const node = createNode.createNode(value, tag, ctx);
        if (flow && identity.isCollection(node))
          node.flow = true;
        setAnchors();
        return node;
      }
      /**
       * Convert a key and a value into a `Pair` using the current schema,
       * recursively wrapping all values as `Scalar` or `Collection` nodes.
       */
      createPair(key, value, options = {}) {
        const k = this.createNode(key, null, options);
        const v = this.createNode(value, null, options);
        return new Pair.Pair(k, v);
      }
      /**
       * Removes a value from the document.
       * @returns `true` if the item was found and removed.
       */
      delete(key) {
        return assertCollection(this.contents) ? this.contents.delete(key) : false;
      }
      /**
       * Removes a value from the document.
       * @returns `true` if the item was found and removed.
       */
      deleteIn(path13) {
        if (Collection.isEmptyPath(path13)) {
          if (this.contents == null)
            return false;
          this.contents = null;
          return true;
        }
        return assertCollection(this.contents) ? this.contents.deleteIn(path13) : false;
      }
      /**
       * Returns item at `key`, or `undefined` if not found. By default unwraps
       * scalar values from their surrounding node; to disable set `keepScalar` to
       * `true` (collections are always returned intact).
       */
      get(key, keepScalar) {
        return identity.isCollection(this.contents) ? this.contents.get(key, keepScalar) : void 0;
      }
      /**
       * Returns item at `path`, or `undefined` if not found. By default unwraps
       * scalar values from their surrounding node; to disable set `keepScalar` to
       * `true` (collections are always returned intact).
       */
      getIn(path13, keepScalar) {
        if (Collection.isEmptyPath(path13))
          return !keepScalar && identity.isScalar(this.contents) ? this.contents.value : this.contents;
        return identity.isCollection(this.contents) ? this.contents.getIn(path13, keepScalar) : void 0;
      }
      /**
       * Checks if the document includes a value with the key `key`.
       */
      has(key) {
        return identity.isCollection(this.contents) ? this.contents.has(key) : false;
      }
      /**
       * Checks if the document includes a value at `path`.
       */
      hasIn(path13) {
        if (Collection.isEmptyPath(path13))
          return this.contents !== void 0;
        return identity.isCollection(this.contents) ? this.contents.hasIn(path13) : false;
      }
      /**
       * Sets a value in this document. For `!!set`, `value` needs to be a
       * boolean to add/remove the item from the set.
       */
      set(key, value) {
        if (this.contents == null) {
          this.contents = Collection.collectionFromPath(this.schema, [key], value);
        } else if (assertCollection(this.contents)) {
          this.contents.set(key, value);
        }
      }
      /**
       * Sets a value in this document. For `!!set`, `value` needs to be a
       * boolean to add/remove the item from the set.
       */
      setIn(path13, value) {
        if (Collection.isEmptyPath(path13)) {
          this.contents = value;
        } else if (this.contents == null) {
          this.contents = Collection.collectionFromPath(this.schema, Array.from(path13), value);
        } else if (assertCollection(this.contents)) {
          this.contents.setIn(path13, value);
        }
      }
      /**
       * Change the YAML version and schema used by the document.
       * A `null` version disables support for directives, explicit tags, anchors, and aliases.
       * It also requires the `schema` option to be given as a `Schema` instance value.
       *
       * Overrides all previously set schema options.
       */
      setSchema(version, options = {}) {
        if (typeof version === "number")
          version = String(version);
        let opt;
        switch (version) {
          case "1.1":
            if (this.directives)
              this.directives.yaml.version = "1.1";
            else
              this.directives = new directives.Directives({ version: "1.1" });
            opt = { resolveKnownTags: false, schema: "yaml-1.1" };
            break;
          case "1.2":
          case "next":
            if (this.directives)
              this.directives.yaml.version = version;
            else
              this.directives = new directives.Directives({ version });
            opt = { resolveKnownTags: true, schema: "core" };
            break;
          case null:
            if (this.directives)
              delete this.directives;
            opt = null;
            break;
          default: {
            const sv = JSON.stringify(version);
            throw new Error(`Expected '1.1', '1.2' or null as first argument, but found: ${sv}`);
          }
        }
        if (options.schema instanceof Object)
          this.schema = options.schema;
        else if (opt)
          this.schema = new Schema.Schema(Object.assign(opt, options));
        else
          throw new Error(`With a null YAML version, the { schema: Schema } option is required`);
      }
      // json & jsonArg are only used from toJSON()
      toJS({ json, jsonArg, mapAsMap, maxAliasCount, onAnchor, reviver } = {}) {
        const ctx = {
          anchors: /* @__PURE__ */ new Map(),
          doc: this,
          keep: !json,
          mapAsMap: mapAsMap === true,
          mapKeyWarned: false,
          maxAliasCount: typeof maxAliasCount === "number" ? maxAliasCount : 100
        };
        const res = toJS.toJS(this.contents, jsonArg ?? "", ctx);
        if (typeof onAnchor === "function")
          for (const { count, res: res2 } of ctx.anchors.values())
            onAnchor(res2, count);
        return typeof reviver === "function" ? applyReviver.applyReviver(reviver, { "": res }, "", res) : res;
      }
      /**
       * A JSON representation of the document `contents`.
       *
       * @param jsonArg Used by `JSON.stringify` to indicate the array index or
       *   property name.
       */
      toJSON(jsonArg, onAnchor) {
        return this.toJS({ json: true, jsonArg, mapAsMap: false, onAnchor });
      }
      /** A YAML representation of the document. */
      toString(options = {}) {
        if (this.errors.length > 0)
          throw new Error("Document with errors cannot be stringified");
        if ("indent" in options && (!Number.isInteger(options.indent) || Number(options.indent) <= 0)) {
          const s = JSON.stringify(options.indent);
          throw new Error(`"indent" option must be a positive integer, not ${s}`);
        }
        return stringifyDocument.stringifyDocument(this, options);
      }
    };
    function assertCollection(contents) {
      if (identity.isCollection(contents))
        return true;
      throw new Error("Expected a YAML collection as document contents");
    }
    exports.Document = Document;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/errors.js
var require_errors = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/errors.js"(exports) {
    "use strict";
    var YAMLError = class extends Error {
      constructor(name, pos, code, message2) {
        super();
        this.name = name;
        this.code = code;
        this.message = message2;
        this.pos = pos;
      }
    };
    var YAMLParseError = class extends YAMLError {
      constructor(pos, code, message2) {
        super("YAMLParseError", pos, code, message2);
      }
    };
    var YAMLWarning = class extends YAMLError {
      constructor(pos, code, message2) {
        super("YAMLWarning", pos, code, message2);
      }
    };
    var prettifyError = (src, lc) => (error) => {
      if (error.pos[0] === -1)
        return;
      error.linePos = error.pos.map((pos) => lc.linePos(pos));
      const { line, col } = error.linePos[0];
      error.message += ` at line ${line}, column ${col}`;
      let ci = col - 1;
      let lineStr = src.substring(lc.lineStarts[line - 1], lc.lineStarts[line]).replace(/[\n\r]+$/, "");
      if (ci >= 60 && lineStr.length > 80) {
        const trimStart = Math.min(ci - 39, lineStr.length - 79);
        lineStr = "\u2026" + lineStr.substring(trimStart);
        ci -= trimStart - 1;
      }
      if (lineStr.length > 80)
        lineStr = lineStr.substring(0, 79) + "\u2026";
      if (line > 1 && /^ *$/.test(lineStr.substring(0, ci))) {
        let prev = src.substring(lc.lineStarts[line - 2], lc.lineStarts[line - 1]);
        if (prev.length > 80)
          prev = prev.substring(0, 79) + "\u2026\n";
        lineStr = prev + lineStr;
      }
      if (/[^ ]/.test(lineStr)) {
        let count = 1;
        const end = error.linePos[1];
        if (end?.line === line && end.col > col) {
          count = Math.max(1, Math.min(end.col - col, 80 - ci));
        }
        const pointer = " ".repeat(ci) + "^".repeat(count);
        error.message += `:

${lineStr}
${pointer}
`;
      }
    };
    exports.YAMLError = YAMLError;
    exports.YAMLParseError = YAMLParseError;
    exports.YAMLWarning = YAMLWarning;
    exports.prettifyError = prettifyError;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-props.js
var require_resolve_props = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-props.js"(exports) {
    "use strict";
    function resolveProps(tokens, { flow, indicator, next, offset, onError, parentIndent, startOnNewline }) {
      let spaceBefore = false;
      let atNewline = startOnNewline;
      let hasSpace = startOnNewline;
      let comment = "";
      let commentSep = "";
      let hasNewline = false;
      let reqSpace = false;
      let tab = null;
      let anchor = null;
      let tag = null;
      let newlineAfterProp = null;
      let comma = null;
      let found = null;
      let start = null;
      for (const token of tokens) {
        if (reqSpace) {
          if (token.type !== "space" && token.type !== "newline" && token.type !== "comma")
            onError(token.offset, "MISSING_CHAR", "Tags and anchors must be separated from the next token by white space");
          reqSpace = false;
        }
        if (tab) {
          if (atNewline && token.type !== "comment" && token.type !== "newline") {
            onError(tab, "TAB_AS_INDENT", "Tabs are not allowed as indentation");
          }
          tab = null;
        }
        switch (token.type) {
          case "space":
            if (!flow && (indicator !== "doc-start" || next?.type !== "flow-collection") && token.source.includes("	")) {
              tab = token;
            }
            hasSpace = true;
            break;
          case "comment": {
            if (!hasSpace)
              onError(token, "MISSING_CHAR", "Comments must be separated from other tokens by white space characters");
            const cb = token.source.substring(1) || " ";
            if (!comment)
              comment = cb;
            else
              comment += commentSep + cb;
            commentSep = "";
            atNewline = false;
            break;
          }
          case "newline":
            if (atNewline) {
              if (comment)
                comment += token.source;
              else if (!found || indicator !== "seq-item-ind")
                spaceBefore = true;
            } else
              commentSep += token.source;
            atNewline = true;
            hasNewline = true;
            if (anchor || tag)
              newlineAfterProp = token;
            hasSpace = true;
            break;
          case "anchor":
            if (anchor)
              onError(token, "MULTIPLE_ANCHORS", "A node can have at most one anchor");
            if (token.source.endsWith(":"))
              onError(token.offset + token.source.length - 1, "BAD_ALIAS", "Anchor ending in : is ambiguous", true);
            anchor = token;
            start ?? (start = token.offset);
            atNewline = false;
            hasSpace = false;
            reqSpace = true;
            break;
          case "tag": {
            if (tag)
              onError(token, "MULTIPLE_TAGS", "A node can have at most one tag");
            tag = token;
            start ?? (start = token.offset);
            atNewline = false;
            hasSpace = false;
            reqSpace = true;
            break;
          }
          case indicator:
            if (anchor || tag)
              onError(token, "BAD_PROP_ORDER", `Anchors and tags must be after the ${token.source} indicator`);
            if (found)
              onError(token, "UNEXPECTED_TOKEN", `Unexpected ${token.source} in ${flow ?? "collection"}`);
            found = token;
            atNewline = indicator === "seq-item-ind" || indicator === "explicit-key-ind";
            hasSpace = false;
            break;
          case "comma":
            if (flow) {
              if (comma)
                onError(token, "UNEXPECTED_TOKEN", `Unexpected , in ${flow}`);
              comma = token;
              atNewline = false;
              hasSpace = false;
              break;
            }
          // else fallthrough
          default:
            onError(token, "UNEXPECTED_TOKEN", `Unexpected ${token.type} token`);
            atNewline = false;
            hasSpace = false;
        }
      }
      const last = tokens[tokens.length - 1];
      const end = last ? last.offset + last.source.length : offset;
      if (reqSpace && next && next.type !== "space" && next.type !== "newline" && next.type !== "comma" && (next.type !== "scalar" || next.source !== "")) {
        onError(next.offset, "MISSING_CHAR", "Tags and anchors must be separated from the next token by white space");
      }
      if (tab && (atNewline && tab.indent <= parentIndent || next?.type === "block-map" || next?.type === "block-seq"))
        onError(tab, "TAB_AS_INDENT", "Tabs are not allowed as indentation");
      return {
        comma,
        found,
        spaceBefore,
        comment,
        hasNewline,
        anchor,
        tag,
        newlineAfterProp,
        end,
        start: start ?? end
      };
    }
    exports.resolveProps = resolveProps;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/util-contains-newline.js
var require_util_contains_newline = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/util-contains-newline.js"(exports) {
    "use strict";
    function containsNewline(key) {
      if (!key)
        return null;
      switch (key.type) {
        case "alias":
        case "scalar":
        case "double-quoted-scalar":
        case "single-quoted-scalar":
          if (key.source.includes("\n"))
            return true;
          if (key.end) {
            for (const st of key.end)
              if (st.type === "newline")
                return true;
          }
          return false;
        case "flow-collection":
          for (const it of key.items) {
            for (const st of it.start)
              if (st.type === "newline")
                return true;
            if (it.sep) {
              for (const st of it.sep)
                if (st.type === "newline")
                  return true;
            }
            if (containsNewline(it.key) || containsNewline(it.value))
              return true;
          }
          return false;
        default:
          return true;
      }
    }
    exports.containsNewline = containsNewline;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/util-flow-indent-check.js
var require_util_flow_indent_check = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/util-flow-indent-check.js"(exports) {
    "use strict";
    var utilContainsNewline = require_util_contains_newline();
    function flowIndentCheck(indent, fc, onError) {
      if (fc?.type === "flow-collection") {
        const end = fc.end[0];
        if (end.indent === indent && (end.source === "]" || end.source === "}") && utilContainsNewline.containsNewline(fc)) {
          const msg = "Flow end indicator should be more indented than parent";
          onError(end, "BAD_INDENT", msg, true);
        }
      }
    }
    exports.flowIndentCheck = flowIndentCheck;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/util-map-includes.js
var require_util_map_includes = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/util-map-includes.js"(exports) {
    "use strict";
    var identity = require_identity();
    function mapIncludes(ctx, items, search) {
      const { uniqueKeys } = ctx.options;
      if (uniqueKeys === false)
        return false;
      const isEqual = typeof uniqueKeys === "function" ? uniqueKeys : (a, b) => a === b || identity.isScalar(a) && identity.isScalar(b) && a.value === b.value;
      return items.some((pair) => isEqual(pair.key, search));
    }
    exports.mapIncludes = mapIncludes;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-block-map.js
var require_resolve_block_map = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-block-map.js"(exports) {
    "use strict";
    var Pair = require_Pair();
    var YAMLMap2 = require_YAMLMap();
    var resolveProps = require_resolve_props();
    var utilContainsNewline = require_util_contains_newline();
    var utilFlowIndentCheck = require_util_flow_indent_check();
    var utilMapIncludes = require_util_map_includes();
    var startColMsg = "All mapping items must start at the same column";
    function resolveBlockMap({ composeNode, composeEmptyNode }, ctx, bm, onError, tag) {
      const NodeClass = tag?.nodeClass ?? YAMLMap2.YAMLMap;
      const map = new NodeClass(ctx.schema);
      if (ctx.atRoot)
        ctx.atRoot = false;
      let offset = bm.offset;
      let commentEnd = null;
      for (const collItem of bm.items) {
        const { start, key, sep: sep3, value } = collItem;
        const keyProps = resolveProps.resolveProps(start, {
          indicator: "explicit-key-ind",
          next: key ?? sep3?.[0],
          offset,
          onError,
          parentIndent: bm.indent,
          startOnNewline: true
        });
        const implicitKey = !keyProps.found;
        if (implicitKey) {
          if (key) {
            if (key.type === "block-seq")
              onError(offset, "BLOCK_AS_IMPLICIT_KEY", "A block sequence may not be used as an implicit map key");
            else if ("indent" in key && key.indent !== bm.indent)
              onError(offset, "BAD_INDENT", startColMsg);
          }
          if (!keyProps.anchor && !keyProps.tag && !sep3) {
            commentEnd = keyProps.end;
            if (keyProps.comment) {
              if (map.comment)
                map.comment += "\n" + keyProps.comment;
              else
                map.comment = keyProps.comment;
            }
            continue;
          }
          if (keyProps.newlineAfterProp || utilContainsNewline.containsNewline(key)) {
            onError(key ?? start[start.length - 1], "MULTILINE_IMPLICIT_KEY", "Implicit keys need to be on a single line");
          }
        } else if (keyProps.found?.indent !== bm.indent) {
          onError(offset, "BAD_INDENT", startColMsg);
        }
        ctx.atKey = true;
        const keyStart = keyProps.end;
        const keyNode = key ? composeNode(ctx, key, keyProps, onError) : composeEmptyNode(ctx, keyStart, start, null, keyProps, onError);
        if (ctx.schema.compat)
          utilFlowIndentCheck.flowIndentCheck(bm.indent, key, onError);
        ctx.atKey = false;
        if (utilMapIncludes.mapIncludes(ctx, map.items, keyNode))
          onError(keyStart, "DUPLICATE_KEY", "Map keys must be unique");
        const valueProps = resolveProps.resolveProps(sep3 ?? [], {
          indicator: "map-value-ind",
          next: value,
          offset: keyNode.range[2],
          onError,
          parentIndent: bm.indent,
          startOnNewline: !key || key.type === "block-scalar"
        });
        offset = valueProps.end;
        if (valueProps.found) {
          if (implicitKey) {
            if (value?.type === "block-map" && !valueProps.hasNewline)
              onError(offset, "BLOCK_AS_IMPLICIT_KEY", "Nested mappings are not allowed in compact mappings");
            if (ctx.options.strict && keyProps.start < valueProps.found.offset - 1024)
              onError(keyNode.range, "KEY_OVER_1024_CHARS", "The : indicator must be at most 1024 chars after the start of an implicit block mapping key");
          }
          const valueNode = value ? composeNode(ctx, value, valueProps, onError) : composeEmptyNode(ctx, offset, sep3, null, valueProps, onError);
          if (ctx.schema.compat)
            utilFlowIndentCheck.flowIndentCheck(bm.indent, value, onError);
          offset = valueNode.range[2];
          const pair = new Pair.Pair(keyNode, valueNode);
          if (ctx.options.keepSourceTokens)
            pair.srcToken = collItem;
          map.items.push(pair);
        } else {
          if (implicitKey)
            onError(keyNode.range, "MISSING_CHAR", "Implicit map keys need to be followed by map values");
          if (valueProps.comment) {
            if (keyNode.comment)
              keyNode.comment += "\n" + valueProps.comment;
            else
              keyNode.comment = valueProps.comment;
          }
          const pair = new Pair.Pair(keyNode);
          if (ctx.options.keepSourceTokens)
            pair.srcToken = collItem;
          map.items.push(pair);
        }
      }
      if (commentEnd && commentEnd < offset)
        onError(commentEnd, "IMPOSSIBLE", "Map comment with trailing content");
      map.range = [bm.offset, offset, commentEnd ?? offset];
      return map;
    }
    exports.resolveBlockMap = resolveBlockMap;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-block-seq.js
var require_resolve_block_seq = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-block-seq.js"(exports) {
    "use strict";
    var YAMLSeq2 = require_YAMLSeq();
    var resolveProps = require_resolve_props();
    var utilFlowIndentCheck = require_util_flow_indent_check();
    function resolveBlockSeq({ composeNode, composeEmptyNode }, ctx, bs, onError, tag) {
      const NodeClass = tag?.nodeClass ?? YAMLSeq2.YAMLSeq;
      const seq = new NodeClass(ctx.schema);
      if (ctx.atRoot)
        ctx.atRoot = false;
      if (ctx.atKey)
        ctx.atKey = false;
      let offset = bs.offset;
      let commentEnd = null;
      for (const { start, value } of bs.items) {
        const props = resolveProps.resolveProps(start, {
          indicator: "seq-item-ind",
          next: value,
          offset,
          onError,
          parentIndent: bs.indent,
          startOnNewline: true
        });
        if (!props.found) {
          if (props.anchor || props.tag || value) {
            if (value?.type === "block-seq")
              onError(props.end, "BAD_INDENT", "All sequence items must start at the same column");
            else
              onError(offset, "MISSING_CHAR", "Sequence item without - indicator");
          } else {
            commentEnd = props.end;
            if (props.comment)
              seq.comment = props.comment;
            continue;
          }
        }
        const node = value ? composeNode(ctx, value, props, onError) : composeEmptyNode(ctx, props.end, start, null, props, onError);
        if (ctx.schema.compat)
          utilFlowIndentCheck.flowIndentCheck(bs.indent, value, onError);
        offset = node.range[2];
        seq.items.push(node);
      }
      seq.range = [bs.offset, offset, commentEnd ?? offset];
      return seq;
    }
    exports.resolveBlockSeq = resolveBlockSeq;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-end.js
var require_resolve_end = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-end.js"(exports) {
    "use strict";
    function resolveEnd(end, offset, reqSpace, onError) {
      let comment = "";
      if (end) {
        let hasSpace = false;
        let sep3 = "";
        for (const token of end) {
          const { source, type } = token;
          switch (type) {
            case "space":
              hasSpace = true;
              break;
            case "comment": {
              if (reqSpace && !hasSpace)
                onError(token, "MISSING_CHAR", "Comments must be separated from other tokens by white space characters");
              const cb = source.substring(1) || " ";
              if (!comment)
                comment = cb;
              else
                comment += sep3 + cb;
              sep3 = "";
              break;
            }
            case "newline":
              if (comment)
                sep3 += source;
              hasSpace = true;
              break;
            default:
              onError(token, "UNEXPECTED_TOKEN", `Unexpected ${type} at node end`);
          }
          offset += source.length;
        }
      }
      return { comment, offset };
    }
    exports.resolveEnd = resolveEnd;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-flow-collection.js
var require_resolve_flow_collection = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-flow-collection.js"(exports) {
    "use strict";
    var identity = require_identity();
    var Pair = require_Pair();
    var YAMLMap2 = require_YAMLMap();
    var YAMLSeq2 = require_YAMLSeq();
    var resolveEnd = require_resolve_end();
    var resolveProps = require_resolve_props();
    var utilContainsNewline = require_util_contains_newline();
    var utilMapIncludes = require_util_map_includes();
    var blockMsg = "Block collections are not allowed within flow collections";
    var isBlock = (token) => token && (token.type === "block-map" || token.type === "block-seq");
    function resolveFlowCollection({ composeNode, composeEmptyNode }, ctx, fc, onError, tag) {
      const isMap = fc.start.source === "{";
      const fcName = isMap ? "flow map" : "flow sequence";
      const NodeClass = tag?.nodeClass ?? (isMap ? YAMLMap2.YAMLMap : YAMLSeq2.YAMLSeq);
      const coll = new NodeClass(ctx.schema);
      coll.flow = true;
      const atRoot = ctx.atRoot;
      if (atRoot)
        ctx.atRoot = false;
      if (ctx.atKey)
        ctx.atKey = false;
      let offset = fc.offset + fc.start.source.length;
      for (let i = 0; i < fc.items.length; ++i) {
        const collItem = fc.items[i];
        const { start, key, sep: sep3, value } = collItem;
        const props = resolveProps.resolveProps(start, {
          flow: fcName,
          indicator: "explicit-key-ind",
          next: key ?? sep3?.[0],
          offset,
          onError,
          parentIndent: fc.indent,
          startOnNewline: false
        });
        if (!props.found) {
          if (!props.anchor && !props.tag && !sep3 && !value) {
            if (i === 0 && props.comma)
              onError(props.comma, "UNEXPECTED_TOKEN", `Unexpected , in ${fcName}`);
            else if (i < fc.items.length - 1)
              onError(props.start, "UNEXPECTED_TOKEN", `Unexpected empty item in ${fcName}`);
            if (props.comment) {
              if (coll.comment)
                coll.comment += "\n" + props.comment;
              else
                coll.comment = props.comment;
            }
            offset = props.end;
            continue;
          }
          if (!isMap && ctx.options.strict && utilContainsNewline.containsNewline(key))
            onError(
              key,
              // checked by containsNewline()
              "MULTILINE_IMPLICIT_KEY",
              "Implicit keys of flow sequence pairs need to be on a single line"
            );
        }
        if (i === 0) {
          if (props.comma)
            onError(props.comma, "UNEXPECTED_TOKEN", `Unexpected , in ${fcName}`);
        } else {
          if (!props.comma)
            onError(props.start, "MISSING_CHAR", `Missing , between ${fcName} items`);
          if (props.comment) {
            let prevItemComment = "";
            loop: for (const st of start) {
              switch (st.type) {
                case "comma":
                case "space":
                  break;
                case "comment":
                  prevItemComment = st.source.substring(1);
                  break loop;
                default:
                  break loop;
              }
            }
            if (prevItemComment) {
              let prev = coll.items[coll.items.length - 1];
              if (identity.isPair(prev))
                prev = prev.value ?? prev.key;
              if (prev.comment)
                prev.comment += "\n" + prevItemComment;
              else
                prev.comment = prevItemComment;
              props.comment = props.comment.substring(prevItemComment.length + 1);
            }
          }
        }
        if (!isMap && !sep3 && !props.found) {
          const valueNode = value ? composeNode(ctx, value, props, onError) : composeEmptyNode(ctx, props.end, sep3, null, props, onError);
          coll.items.push(valueNode);
          offset = valueNode.range[2];
          if (isBlock(value))
            onError(valueNode.range, "BLOCK_IN_FLOW", blockMsg);
        } else {
          ctx.atKey = true;
          const keyStart = props.end;
          const keyNode = key ? composeNode(ctx, key, props, onError) : composeEmptyNode(ctx, keyStart, start, null, props, onError);
          if (isBlock(key))
            onError(keyNode.range, "BLOCK_IN_FLOW", blockMsg);
          ctx.atKey = false;
          const valueProps = resolveProps.resolveProps(sep3 ?? [], {
            flow: fcName,
            indicator: "map-value-ind",
            next: value,
            offset: keyNode.range[2],
            onError,
            parentIndent: fc.indent,
            startOnNewline: false
          });
          if (valueProps.found) {
            if (!isMap && !props.found && ctx.options.strict) {
              if (sep3)
                for (const st of sep3) {
                  if (st === valueProps.found)
                    break;
                  if (st.type === "newline") {
                    onError(st, "MULTILINE_IMPLICIT_KEY", "Implicit keys of flow sequence pairs need to be on a single line");
                    break;
                  }
                }
              if (props.start < valueProps.found.offset - 1024)
                onError(valueProps.found, "KEY_OVER_1024_CHARS", "The : indicator must be at most 1024 chars after the start of an implicit flow sequence key");
            }
          } else if (value) {
            if ("source" in value && value.source?.[0] === ":")
              onError(value, "MISSING_CHAR", `Missing space after : in ${fcName}`);
            else
              onError(valueProps.start, "MISSING_CHAR", `Missing , or : between ${fcName} items`);
          }
          const valueNode = value ? composeNode(ctx, value, valueProps, onError) : valueProps.found ? composeEmptyNode(ctx, valueProps.end, sep3, null, valueProps, onError) : null;
          if (valueNode) {
            if (isBlock(value))
              onError(valueNode.range, "BLOCK_IN_FLOW", blockMsg);
          } else if (valueProps.comment) {
            if (keyNode.comment)
              keyNode.comment += "\n" + valueProps.comment;
            else
              keyNode.comment = valueProps.comment;
          }
          const pair = new Pair.Pair(keyNode, valueNode);
          if (ctx.options.keepSourceTokens)
            pair.srcToken = collItem;
          if (isMap) {
            const map = coll;
            if (utilMapIncludes.mapIncludes(ctx, map.items, keyNode))
              onError(keyStart, "DUPLICATE_KEY", "Map keys must be unique");
            map.items.push(pair);
          } else {
            const map = new YAMLMap2.YAMLMap(ctx.schema);
            map.flow = true;
            map.items.push(pair);
            const endRange = (valueNode ?? keyNode).range;
            map.range = [keyNode.range[0], endRange[1], endRange[2]];
            coll.items.push(map);
          }
          offset = valueNode ? valueNode.range[2] : valueProps.end;
        }
      }
      const expectedEnd = isMap ? "}" : "]";
      const [ce, ...ee] = fc.end;
      let cePos = offset;
      if (ce?.source === expectedEnd)
        cePos = ce.offset + ce.source.length;
      else {
        const name = fcName[0].toUpperCase() + fcName.substring(1);
        const msg = atRoot ? `${name} must end with a ${expectedEnd}` : `${name} in block collection must be sufficiently indented and end with a ${expectedEnd}`;
        onError(offset, atRoot ? "MISSING_CHAR" : "BAD_INDENT", msg);
        if (ce && ce.source.length !== 1)
          ee.unshift(ce);
      }
      if (ee.length > 0) {
        const end = resolveEnd.resolveEnd(ee, cePos, ctx.options.strict, onError);
        if (end.comment) {
          if (coll.comment)
            coll.comment += "\n" + end.comment;
          else
            coll.comment = end.comment;
        }
        coll.range = [fc.offset, cePos, end.offset];
      } else {
        coll.range = [fc.offset, cePos, cePos];
      }
      return coll;
    }
    exports.resolveFlowCollection = resolveFlowCollection;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/compose-collection.js
var require_compose_collection = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/compose-collection.js"(exports) {
    "use strict";
    var identity = require_identity();
    var Scalar2 = require_Scalar();
    var YAMLMap2 = require_YAMLMap();
    var YAMLSeq2 = require_YAMLSeq();
    var resolveBlockMap = require_resolve_block_map();
    var resolveBlockSeq = require_resolve_block_seq();
    var resolveFlowCollection = require_resolve_flow_collection();
    function resolveCollection(CN, ctx, token, onError, tagName, tag) {
      const coll = token.type === "block-map" ? resolveBlockMap.resolveBlockMap(CN, ctx, token, onError, tag) : token.type === "block-seq" ? resolveBlockSeq.resolveBlockSeq(CN, ctx, token, onError, tag) : resolveFlowCollection.resolveFlowCollection(CN, ctx, token, onError, tag);
      const Coll = coll.constructor;
      if (tagName === "!" || tagName === Coll.tagName) {
        coll.tag = Coll.tagName;
        return coll;
      }
      if (tagName)
        coll.tag = tagName;
      return coll;
    }
    function composeCollection(CN, ctx, token, props, onError) {
      const tagToken = props.tag;
      const tagName = !tagToken ? null : ctx.directives.tagName(tagToken.source, (msg) => onError(tagToken, "TAG_RESOLVE_FAILED", msg));
      if (token.type === "block-seq") {
        const { anchor, newlineAfterProp: nl } = props;
        const lastProp = anchor && tagToken ? anchor.offset > tagToken.offset ? anchor : tagToken : anchor ?? tagToken;
        if (lastProp && (!nl || nl.offset < lastProp.offset)) {
          const message2 = "Missing newline after block sequence props";
          onError(lastProp, "MISSING_CHAR", message2);
        }
      }
      const expType = token.type === "block-map" ? "map" : token.type === "block-seq" ? "seq" : token.start.source === "{" ? "map" : "seq";
      if (!tagToken || !tagName || tagName === "!" || tagName === YAMLMap2.YAMLMap.tagName && expType === "map" || tagName === YAMLSeq2.YAMLSeq.tagName && expType === "seq") {
        return resolveCollection(CN, ctx, token, onError, tagName);
      }
      let tag = ctx.schema.tags.find((t) => t.tag === tagName && t.collection === expType);
      if (!tag) {
        const kt = ctx.schema.knownTags[tagName];
        if (kt?.collection === expType) {
          ctx.schema.tags.push(Object.assign({}, kt, { default: false }));
          tag = kt;
        } else {
          if (kt) {
            onError(tagToken, "BAD_COLLECTION_TYPE", `${kt.tag} used for ${expType} collection, but expects ${kt.collection ?? "scalar"}`, true);
          } else {
            onError(tagToken, "TAG_RESOLVE_FAILED", `Unresolved tag: ${tagName}`, true);
          }
          return resolveCollection(CN, ctx, token, onError, tagName);
        }
      }
      const coll = resolveCollection(CN, ctx, token, onError, tagName, tag);
      const res = tag.resolve?.(coll, (msg) => onError(tagToken, "TAG_RESOLVE_FAILED", msg), ctx.options) ?? coll;
      const node = identity.isNode(res) ? res : new Scalar2.Scalar(res);
      node.range = coll.range;
      node.tag = tagName;
      if (tag?.format)
        node.format = tag.format;
      return node;
    }
    exports.composeCollection = composeCollection;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-block-scalar.js
var require_resolve_block_scalar = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-block-scalar.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    function resolveBlockScalar(ctx, scalar, onError) {
      const start = scalar.offset;
      const header = parseBlockScalarHeader(scalar, ctx.options.strict, onError);
      if (!header)
        return { value: "", type: null, comment: "", range: [start, start, start] };
      const type = header.mode === ">" ? Scalar2.Scalar.BLOCK_FOLDED : Scalar2.Scalar.BLOCK_LITERAL;
      const lines = scalar.source ? splitLines(scalar.source) : [];
      let chompStart = lines.length;
      for (let i = lines.length - 1; i >= 0; --i) {
        const content = lines[i][1];
        if (content === "" || content === "\r")
          chompStart = i;
        else
          break;
      }
      if (chompStart === 0) {
        const value2 = header.chomp === "+" && lines.length > 0 ? "\n".repeat(Math.max(1, lines.length - 1)) : "";
        let end2 = start + header.length;
        if (scalar.source)
          end2 += scalar.source.length;
        return { value: value2, type, comment: header.comment, range: [start, end2, end2] };
      }
      let trimIndent = scalar.indent + header.indent;
      let offset = scalar.offset + header.length;
      let contentStart = 0;
      for (let i = 0; i < chompStart; ++i) {
        const [indent, content] = lines[i];
        if (content === "" || content === "\r") {
          if (header.indent === 0 && indent.length > trimIndent)
            trimIndent = indent.length;
        } else {
          if (indent.length < trimIndent) {
            const message2 = "Block scalars with more-indented leading empty lines must use an explicit indentation indicator";
            onError(offset + indent.length, "MISSING_CHAR", message2);
          }
          if (header.indent === 0)
            trimIndent = indent.length;
          contentStart = i;
          if (trimIndent === 0 && !ctx.atRoot) {
            const message2 = "Block scalar values in collections must be indented";
            onError(offset, "BAD_INDENT", message2);
          }
          break;
        }
        offset += indent.length + content.length + 1;
      }
      for (let i = lines.length - 1; i >= chompStart; --i) {
        if (lines[i][0].length > trimIndent)
          chompStart = i + 1;
      }
      let value = "";
      let sep3 = "";
      let prevMoreIndented = false;
      for (let i = 0; i < contentStart; ++i)
        value += lines[i][0].slice(trimIndent) + "\n";
      for (let i = contentStart; i < chompStart; ++i) {
        let [indent, content] = lines[i];
        offset += indent.length + content.length + 1;
        const crlf = content[content.length - 1] === "\r";
        if (crlf)
          content = content.slice(0, -1);
        if (content && indent.length < trimIndent) {
          const src = header.indent ? "explicit indentation indicator" : "first line";
          const message2 = `Block scalar lines must not be less indented than their ${src}`;
          onError(offset - content.length - (crlf ? 2 : 1), "BAD_INDENT", message2);
          indent = "";
        }
        if (type === Scalar2.Scalar.BLOCK_LITERAL) {
          value += sep3 + indent.slice(trimIndent) + content;
          sep3 = "\n";
        } else if (indent.length > trimIndent || content[0] === "	") {
          if (sep3 === " ")
            sep3 = "\n";
          else if (!prevMoreIndented && sep3 === "\n")
            sep3 = "\n\n";
          value += sep3 + indent.slice(trimIndent) + content;
          sep3 = "\n";
          prevMoreIndented = true;
        } else if (content === "") {
          if (sep3 === "\n")
            value += "\n";
          else
            sep3 = "\n";
        } else {
          value += sep3 + content;
          sep3 = " ";
          prevMoreIndented = false;
        }
      }
      switch (header.chomp) {
        case "-":
          break;
        case "+":
          for (let i = chompStart; i < lines.length; ++i)
            value += "\n" + lines[i][0].slice(trimIndent);
          if (value[value.length - 1] !== "\n")
            value += "\n";
          break;
        default:
          value += "\n";
      }
      const end = start + header.length + scalar.source.length;
      return { value, type, comment: header.comment, range: [start, end, end] };
    }
    function parseBlockScalarHeader({ offset, props }, strict, onError) {
      if (props[0].type !== "block-scalar-header") {
        onError(props[0], "IMPOSSIBLE", "Block scalar header not found");
        return null;
      }
      const { source } = props[0];
      const mode = source[0];
      let indent = 0;
      let chomp = "";
      let error = -1;
      for (let i = 1; i < source.length; ++i) {
        const ch = source[i];
        if (!chomp && (ch === "-" || ch === "+"))
          chomp = ch;
        else {
          const n = Number(ch);
          if (!indent && n)
            indent = n;
          else if (error === -1)
            error = offset + i;
        }
      }
      if (error !== -1)
        onError(error, "UNEXPECTED_TOKEN", `Block scalar header includes extra characters: ${source}`);
      let hasSpace = false;
      let comment = "";
      let length = source.length;
      for (let i = 1; i < props.length; ++i) {
        const token = props[i];
        switch (token.type) {
          case "space":
            hasSpace = true;
          // fallthrough
          case "newline":
            length += token.source.length;
            break;
          case "comment":
            if (strict && !hasSpace) {
              const message2 = "Comments must be separated from other tokens by white space characters";
              onError(token, "MISSING_CHAR", message2);
            }
            length += token.source.length;
            comment = token.source.substring(1);
            break;
          case "error":
            onError(token, "UNEXPECTED_TOKEN", token.message);
            length += token.source.length;
            break;
          /* istanbul ignore next should not happen */
          default: {
            const message2 = `Unexpected token in block scalar header: ${token.type}`;
            onError(token, "UNEXPECTED_TOKEN", message2);
            const ts = token.source;
            if (ts && typeof ts === "string")
              length += ts.length;
          }
        }
      }
      return { mode, indent, chomp, comment, length };
    }
    function splitLines(source) {
      const split = source.split(/\n( *)/);
      const first = split[0];
      const m = first.match(/^( *)/);
      const line0 = m?.[1] ? [m[1], first.slice(m[1].length)] : ["", first];
      const lines = [line0];
      for (let i = 1; i < split.length; i += 2)
        lines.push([split[i], split[i + 1]]);
      return lines;
    }
    exports.resolveBlockScalar = resolveBlockScalar;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-flow-scalar.js
var require_resolve_flow_scalar = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/resolve-flow-scalar.js"(exports) {
    "use strict";
    var Scalar2 = require_Scalar();
    var resolveEnd = require_resolve_end();
    function resolveFlowScalar(scalar, strict, onError) {
      const { offset, type, source, end } = scalar;
      let _type;
      let value;
      const _onError = (rel, code, msg) => onError(offset + rel, code, msg);
      switch (type) {
        case "scalar":
          _type = Scalar2.Scalar.PLAIN;
          value = plainValue(source, _onError);
          break;
        case "single-quoted-scalar":
          _type = Scalar2.Scalar.QUOTE_SINGLE;
          value = singleQuotedValue(source, _onError);
          break;
        case "double-quoted-scalar":
          _type = Scalar2.Scalar.QUOTE_DOUBLE;
          value = doubleQuotedValue(source, _onError);
          break;
        /* istanbul ignore next should not happen */
        default:
          onError(scalar, "UNEXPECTED_TOKEN", `Expected a flow scalar value, but found: ${type}`);
          return {
            value: "",
            type: null,
            comment: "",
            range: [offset, offset + source.length, offset + source.length]
          };
      }
      const valueEnd = offset + source.length;
      const re = resolveEnd.resolveEnd(end, valueEnd, strict, onError);
      return {
        value,
        type: _type,
        comment: re.comment,
        range: [offset, valueEnd, re.offset]
      };
    }
    function plainValue(source, onError) {
      let badChar = "";
      switch (source[0]) {
        /* istanbul ignore next should not happen */
        case "	":
          badChar = "a tab character";
          break;
        case ",":
          badChar = "flow indicator character ,";
          break;
        case "%":
          badChar = "directive indicator character %";
          break;
        case "|":
        case ">": {
          badChar = `block scalar indicator ${source[0]}`;
          break;
        }
        case "@":
        case "`": {
          badChar = `reserved character ${source[0]}`;
          break;
        }
      }
      if (badChar)
        onError(0, "BAD_SCALAR_START", `Plain value cannot start with ${badChar}`);
      return foldLines(source);
    }
    function singleQuotedValue(source, onError) {
      if (source[source.length - 1] !== "'" || source.length === 1)
        onError(source.length, "MISSING_CHAR", "Missing closing 'quote");
      return foldLines(source.slice(1, -1)).replace(/''/g, "'");
    }
    function foldLines(source) {
      let first, line;
      try {
        first = new RegExp("(.*?)(?<![ 	])[ 	]*\r?\n", "sy");
        line = new RegExp("[ 	]*(.*?)(?:(?<![ 	])[ 	]*)?\r?\n", "sy");
      } catch {
        first = /(.*?)[ \t]*\r?\n/sy;
        line = /[ \t]*(.*?)[ \t]*\r?\n/sy;
      }
      let match = first.exec(source);
      if (!match)
        return source;
      let res = match[1];
      let sep3 = " ";
      let pos = first.lastIndex;
      line.lastIndex = pos;
      while (match = line.exec(source)) {
        if (match[1] === "") {
          if (sep3 === "\n")
            res += sep3;
          else
            sep3 = "\n";
        } else {
          res += sep3 + match[1];
          sep3 = " ";
        }
        pos = line.lastIndex;
      }
      const last = /[ \t]*(.*)/sy;
      last.lastIndex = pos;
      match = last.exec(source);
      return res + sep3 + (match?.[1] ?? "");
    }
    function doubleQuotedValue(source, onError) {
      let res = "";
      for (let i = 1; i < source.length - 1; ++i) {
        const ch = source[i];
        if (ch === "\r" && source[i + 1] === "\n")
          continue;
        if (ch === "\n") {
          const { fold, offset } = foldNewline(source, i);
          res += fold;
          i = offset;
        } else if (ch === "\\") {
          let next = source[++i];
          const cc = escapeCodes[next];
          if (cc)
            res += cc;
          else if (next === "\n") {
            next = source[i + 1];
            while (next === " " || next === "	")
              next = source[++i + 1];
          } else if (next === "\r" && source[i + 1] === "\n") {
            next = source[++i + 1];
            while (next === " " || next === "	")
              next = source[++i + 1];
          } else if (next === "x" || next === "u" || next === "U") {
            const length = next === "x" ? 2 : next === "u" ? 4 : 8;
            res += parseCharCode(source, i + 1, length, onError);
            i += length;
          } else {
            const raw = source.substr(i - 1, 2);
            onError(i - 1, "BAD_DQ_ESCAPE", `Invalid escape sequence ${raw}`);
            res += raw;
          }
        } else if (ch === " " || ch === "	") {
          const wsStart = i;
          let next = source[i + 1];
          while (next === " " || next === "	")
            next = source[++i + 1];
          if (next !== "\n" && !(next === "\r" && source[i + 2] === "\n"))
            res += i > wsStart ? source.slice(wsStart, i + 1) : ch;
        } else {
          res += ch;
        }
      }
      if (source[source.length - 1] !== '"' || source.length === 1)
        onError(source.length, "MISSING_CHAR", 'Missing closing "quote');
      return res;
    }
    function foldNewline(source, offset) {
      let fold = "";
      let ch = source[offset + 1];
      while (ch === " " || ch === "	" || ch === "\n" || ch === "\r") {
        if (ch === "\r" && source[offset + 2] !== "\n")
          break;
        if (ch === "\n")
          fold += "\n";
        offset += 1;
        ch = source[offset + 1];
      }
      if (!fold)
        fold = " ";
      return { fold, offset };
    }
    var escapeCodes = {
      "0": "\0",
      // null character
      a: "\x07",
      // bell character
      b: "\b",
      // backspace
      e: "\x1B",
      // escape character
      f: "\f",
      // form feed
      n: "\n",
      // line feed
      r: "\r",
      // carriage return
      t: "	",
      // horizontal tab
      v: "\v",
      // vertical tab
      N: "\x85",
      // Unicode next line
      _: "\xA0",
      // Unicode non-breaking space
      L: "\u2028",
      // Unicode line separator
      P: "\u2029",
      // Unicode paragraph separator
      " ": " ",
      '"': '"',
      "/": "/",
      "\\": "\\",
      "	": "	"
    };
    function parseCharCode(source, offset, length, onError) {
      const cc = source.substr(offset, length);
      const ok = cc.length === length && /^[0-9a-fA-F]+$/.test(cc);
      const code = ok ? parseInt(cc, 16) : NaN;
      try {
        return String.fromCodePoint(code);
      } catch {
        const raw = source.substr(offset - 2, length + 2);
        onError(offset - 2, "BAD_DQ_ESCAPE", `Invalid escape sequence ${raw}`);
        return raw;
      }
    }
    exports.resolveFlowScalar = resolveFlowScalar;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/compose-scalar.js
var require_compose_scalar = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/compose-scalar.js"(exports) {
    "use strict";
    var identity = require_identity();
    var Scalar2 = require_Scalar();
    var resolveBlockScalar = require_resolve_block_scalar();
    var resolveFlowScalar = require_resolve_flow_scalar();
    function composeScalar(ctx, token, tagToken, onError) {
      const { value, type, comment, range } = token.type === "block-scalar" ? resolveBlockScalar.resolveBlockScalar(ctx, token, onError) : resolveFlowScalar.resolveFlowScalar(token, ctx.options.strict, onError);
      const tagName = tagToken ? ctx.directives.tagName(tagToken.source, (msg) => onError(tagToken, "TAG_RESOLVE_FAILED", msg)) : null;
      let tag;
      if (ctx.options.stringKeys && ctx.atKey) {
        tag = ctx.schema[identity.SCALAR];
      } else if (tagName)
        tag = findScalarTagByName(ctx.schema, value, tagName, tagToken, onError);
      else if (token.type === "scalar")
        tag = findScalarTagByTest(ctx, value, token, onError);
      else
        tag = ctx.schema[identity.SCALAR];
      let scalar;
      try {
        const res = tag.resolve(value, (msg) => onError(tagToken ?? token, "TAG_RESOLVE_FAILED", msg), ctx.options);
        scalar = identity.isScalar(res) ? res : new Scalar2.Scalar(res);
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error);
        onError(tagToken ?? token, "TAG_RESOLVE_FAILED", msg);
        scalar = new Scalar2.Scalar(value);
      }
      scalar.range = range;
      scalar.source = value;
      if (type)
        scalar.type = type;
      if (tagName)
        scalar.tag = tagName;
      if (tag.format)
        scalar.format = tag.format;
      if (comment)
        scalar.comment = comment;
      return scalar;
    }
    function findScalarTagByName(schema, value, tagName, tagToken, onError) {
      if (tagName === "!")
        return schema[identity.SCALAR];
      const matchWithTest = [];
      for (const tag of schema.tags) {
        if (!tag.collection && tag.tag === tagName) {
          if (tag.default && tag.test)
            matchWithTest.push(tag);
          else
            return tag;
        }
      }
      for (const tag of matchWithTest)
        if (tag.test?.test(value))
          return tag;
      const kt = schema.knownTags[tagName];
      if (kt && !kt.collection) {
        schema.tags.push(Object.assign({}, kt, { default: false, test: void 0 }));
        return kt;
      }
      onError(tagToken, "TAG_RESOLVE_FAILED", `Unresolved tag: ${tagName}`, tagName !== "tag:yaml.org,2002:str");
      return schema[identity.SCALAR];
    }
    function findScalarTagByTest({ atKey, directives, schema }, value, token, onError) {
      const tag = schema.tags.find((tag2) => (tag2.default === true || atKey && tag2.default === "key") && tag2.test?.test(value)) || schema[identity.SCALAR];
      if (schema.compat) {
        const compat = schema.compat.find((tag2) => tag2.default && tag2.test?.test(value)) ?? schema[identity.SCALAR];
        if (tag.tag !== compat.tag) {
          const ts = directives.tagString(tag.tag);
          const cs = directives.tagString(compat.tag);
          const msg = `Value may be parsed as either ${ts} or ${cs}`;
          onError(token, "TAG_RESOLVE_FAILED", msg, true);
        }
      }
      return tag;
    }
    exports.composeScalar = composeScalar;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/util-empty-scalar-position.js
var require_util_empty_scalar_position = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/util-empty-scalar-position.js"(exports) {
    "use strict";
    function emptyScalarPosition(offset, before, pos) {
      if (before) {
        pos ?? (pos = before.length);
        for (let i = pos - 1; i >= 0; --i) {
          let st = before[i];
          switch (st.type) {
            case "space":
            case "comment":
            case "newline":
              offset -= st.source.length;
              continue;
          }
          st = before[++i];
          while (st?.type === "space") {
            offset += st.source.length;
            st = before[++i];
          }
          break;
        }
      }
      return offset;
    }
    exports.emptyScalarPosition = emptyScalarPosition;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/compose-node.js
var require_compose_node = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/compose-node.js"(exports) {
    "use strict";
    var Alias = require_Alias();
    var identity = require_identity();
    var composeCollection = require_compose_collection();
    var composeScalar = require_compose_scalar();
    var resolveEnd = require_resolve_end();
    var utilEmptyScalarPosition = require_util_empty_scalar_position();
    var CN = { composeNode, composeEmptyNode };
    function composeNode(ctx, token, props, onError) {
      const atKey = ctx.atKey;
      const { spaceBefore, comment, anchor, tag } = props;
      let node;
      let isSrcToken = true;
      switch (token.type) {
        case "alias":
          node = composeAlias(ctx, token, onError);
          if (anchor || tag)
            onError(token, "ALIAS_PROPS", "An alias node must not specify any properties");
          break;
        case "scalar":
        case "single-quoted-scalar":
        case "double-quoted-scalar":
        case "block-scalar":
          node = composeScalar.composeScalar(ctx, token, tag, onError);
          if (anchor)
            node.anchor = anchor.source.substring(1);
          break;
        case "block-map":
        case "block-seq":
        case "flow-collection":
          try {
            node = composeCollection.composeCollection(CN, ctx, token, props, onError);
            if (anchor)
              node.anchor = anchor.source.substring(1);
          } catch (error) {
            const message2 = error instanceof Error ? error.message : String(error);
            onError(token, "RESOURCE_EXHAUSTION", message2);
          }
          break;
        default: {
          const message2 = token.type === "error" ? token.message : `Unsupported token (type: ${token.type})`;
          onError(token, "UNEXPECTED_TOKEN", message2);
          isSrcToken = false;
        }
      }
      node ?? (node = composeEmptyNode(ctx, token.offset, void 0, null, props, onError));
      if (anchor && node.anchor === "")
        onError(anchor, "BAD_ALIAS", "Anchor cannot be an empty string");
      if (atKey && ctx.options.stringKeys && (!identity.isScalar(node) || typeof node.value !== "string" || node.tag && node.tag !== "tag:yaml.org,2002:str")) {
        const msg = "With stringKeys, all keys must be strings";
        onError(tag ?? token, "NON_STRING_KEY", msg);
      }
      if (spaceBefore)
        node.spaceBefore = true;
      if (comment) {
        if (token.type === "scalar" && token.source === "")
          node.comment = comment;
        else
          node.commentBefore = comment;
      }
      if (ctx.options.keepSourceTokens && isSrcToken)
        node.srcToken = token;
      return node;
    }
    function composeEmptyNode(ctx, offset, before, pos, { spaceBefore, comment, anchor, tag, end }, onError) {
      const token = {
        type: "scalar",
        offset: utilEmptyScalarPosition.emptyScalarPosition(offset, before, pos),
        indent: -1,
        source: ""
      };
      const node = composeScalar.composeScalar(ctx, token, tag, onError);
      if (anchor) {
        node.anchor = anchor.source.substring(1);
        if (node.anchor === "")
          onError(anchor, "BAD_ALIAS", "Anchor cannot be an empty string");
      }
      if (spaceBefore)
        node.spaceBefore = true;
      if (comment) {
        node.comment = comment;
        node.range[2] = end;
      }
      return node;
    }
    function composeAlias({ options }, { offset, source, end }, onError) {
      const alias = new Alias.Alias(source.substring(1));
      if (alias.source === "")
        onError(offset, "BAD_ALIAS", "Alias cannot be an empty string");
      if (alias.source.endsWith(":"))
        onError(offset + source.length - 1, "BAD_ALIAS", "Alias ending in : is ambiguous", true);
      const valueEnd = offset + source.length;
      const re = resolveEnd.resolveEnd(end, valueEnd, options.strict, onError);
      alias.range = [offset, valueEnd, re.offset];
      if (re.comment)
        alias.comment = re.comment;
      return alias;
    }
    exports.composeEmptyNode = composeEmptyNode;
    exports.composeNode = composeNode;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/compose-doc.js
var require_compose_doc = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/compose-doc.js"(exports) {
    "use strict";
    var Document = require_Document();
    var composeNode = require_compose_node();
    var resolveEnd = require_resolve_end();
    var resolveProps = require_resolve_props();
    function composeDoc(options, directives, { offset, start, value, end }, onError) {
      const opts = Object.assign({ _directives: directives }, options);
      const doc = new Document.Document(void 0, opts);
      const ctx = {
        atKey: false,
        atRoot: true,
        directives: doc.directives,
        options: doc.options,
        schema: doc.schema
      };
      const props = resolveProps.resolveProps(start, {
        indicator: "doc-start",
        next: value ?? end?.[0],
        offset,
        onError,
        parentIndent: 0,
        startOnNewline: true
      });
      if (props.found) {
        doc.directives.docStart = true;
        if (value && (value.type === "block-map" || value.type === "block-seq") && !props.hasNewline)
          onError(props.end, "MISSING_CHAR", "Block collection cannot start on same line with directives-end marker");
      }
      doc.contents = value ? composeNode.composeNode(ctx, value, props, onError) : composeNode.composeEmptyNode(ctx, props.end, start, null, props, onError);
      const contentEnd = doc.contents.range[2];
      const re = resolveEnd.resolveEnd(end, contentEnd, false, onError);
      if (re.comment)
        doc.comment = re.comment;
      doc.range = [offset, contentEnd, re.offset];
      return doc;
    }
    exports.composeDoc = composeDoc;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/composer.js
var require_composer = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/compose/composer.js"(exports) {
    "use strict";
    var node_process = __require("process");
    var directives = require_directives();
    var Document = require_Document();
    var errors = require_errors();
    var identity = require_identity();
    var composeDoc = require_compose_doc();
    var resolveEnd = require_resolve_end();
    function getErrorPos(src) {
      if (typeof src === "number")
        return [src, src + 1];
      if (Array.isArray(src))
        return src.length === 2 ? src : [src[0], src[1]];
      const { offset, source } = src;
      return [offset, offset + (typeof source === "string" ? source.length : 1)];
    }
    function parsePrelude(prelude) {
      let comment = "";
      let atComment = false;
      let afterEmptyLine = false;
      for (let i = 0; i < prelude.length; ++i) {
        const source = prelude[i];
        switch (source[0]) {
          case "#":
            comment += (comment === "" ? "" : afterEmptyLine ? "\n\n" : "\n") + (source.substring(1) || " ");
            atComment = true;
            afterEmptyLine = false;
            break;
          case "%":
            if (prelude[i + 1]?.[0] !== "#")
              i += 1;
            atComment = false;
            break;
          default:
            if (!atComment)
              afterEmptyLine = true;
            atComment = false;
        }
      }
      return { comment, afterEmptyLine };
    }
    var Composer = class {
      constructor(options = {}) {
        this.doc = null;
        this.atDirectives = false;
        this.prelude = [];
        this.errors = [];
        this.warnings = [];
        this.onError = (source, code, message2, warning) => {
          const pos = getErrorPos(source);
          if (warning)
            this.warnings.push(new errors.YAMLWarning(pos, code, message2));
          else
            this.errors.push(new errors.YAMLParseError(pos, code, message2));
        };
        this.directives = new directives.Directives({ version: options.version || "1.2" });
        this.options = options;
      }
      decorate(doc, afterDoc) {
        const { comment, afterEmptyLine } = parsePrelude(this.prelude);
        if (comment) {
          const dc = doc.contents;
          if (afterDoc) {
            doc.comment = doc.comment ? `${doc.comment}
${comment}` : comment;
          } else if (afterEmptyLine || doc.directives.docStart || !dc) {
            doc.commentBefore = comment;
          } else if (identity.isCollection(dc) && !dc.flow && dc.items.length > 0) {
            let it = dc.items[0];
            if (identity.isPair(it))
              it = it.key;
            const cb = it.commentBefore;
            it.commentBefore = cb ? `${comment}
${cb}` : comment;
          } else {
            const cb = dc.commentBefore;
            dc.commentBefore = cb ? `${comment}
${cb}` : comment;
          }
        }
        if (afterDoc) {
          for (let i = 0; i < this.errors.length; ++i)
            doc.errors.push(this.errors[i]);
          for (let i = 0; i < this.warnings.length; ++i)
            doc.warnings.push(this.warnings[i]);
        } else {
          doc.errors = this.errors;
          doc.warnings = this.warnings;
        }
        this.prelude = [];
        this.errors = [];
        this.warnings = [];
      }
      /**
       * Current stream status information.
       *
       * Mostly useful at the end of input for an empty stream.
       */
      streamInfo() {
        return {
          comment: parsePrelude(this.prelude).comment,
          directives: this.directives,
          errors: this.errors,
          warnings: this.warnings
        };
      }
      /**
       * Compose tokens into documents.
       *
       * @param forceDoc - If the stream contains no document, still emit a final document including any comments and directives that would be applied to a subsequent document.
       * @param endOffset - Should be set if `forceDoc` is also set, to set the document range end and to indicate errors correctly.
       */
      *compose(tokens, forceDoc = false, endOffset = -1) {
        for (const token of tokens)
          yield* this.next(token);
        yield* this.end(forceDoc, endOffset);
      }
      /** Advance the composer by one CST token. */
      *next(token) {
        if (node_process.env.LOG_STREAM)
          console.dir(token, { depth: null });
        switch (token.type) {
          case "directive":
            this.directives.add(token.source, (offset, message2, warning) => {
              const pos = getErrorPos(token);
              pos[0] += offset;
              this.onError(pos, "BAD_DIRECTIVE", message2, warning);
            });
            this.prelude.push(token.source);
            this.atDirectives = true;
            break;
          case "document": {
            const doc = composeDoc.composeDoc(this.options, this.directives, token, this.onError);
            if (this.atDirectives && !doc.directives.docStart)
              this.onError(token, "MISSING_CHAR", "Missing directives-end/doc-start indicator line");
            this.decorate(doc, false);
            if (this.doc)
              yield this.doc;
            this.doc = doc;
            this.atDirectives = false;
            break;
          }
          case "byte-order-mark":
          case "space":
            break;
          case "comment":
          case "newline":
            this.prelude.push(token.source);
            break;
          case "error": {
            const msg = token.source ? `${token.message}: ${JSON.stringify(token.source)}` : token.message;
            const error = new errors.YAMLParseError(getErrorPos(token), "UNEXPECTED_TOKEN", msg);
            if (this.atDirectives || !this.doc)
              this.errors.push(error);
            else
              this.doc.errors.push(error);
            break;
          }
          case "doc-end": {
            if (!this.doc) {
              const msg = "Unexpected doc-end without preceding document";
              this.errors.push(new errors.YAMLParseError(getErrorPos(token), "UNEXPECTED_TOKEN", msg));
              break;
            }
            this.doc.directives.docEnd = true;
            const end = resolveEnd.resolveEnd(token.end, token.offset + token.source.length, this.doc.options.strict, this.onError);
            this.decorate(this.doc, true);
            if (end.comment) {
              const dc = this.doc.comment;
              this.doc.comment = dc ? `${dc}
${end.comment}` : end.comment;
            }
            this.doc.range[2] = end.offset;
            break;
          }
          default:
            this.errors.push(new errors.YAMLParseError(getErrorPos(token), "UNEXPECTED_TOKEN", `Unsupported token ${token.type}`));
        }
      }
      /**
       * Call at end of input to yield any remaining document.
       *
       * @param forceDoc - If the stream contains no document, still emit a final document including any comments and directives that would be applied to a subsequent document.
       * @param endOffset - Should be set if `forceDoc` is also set, to set the document range end and to indicate errors correctly.
       */
      *end(forceDoc = false, endOffset = -1) {
        if (this.doc) {
          this.decorate(this.doc, true);
          yield this.doc;
          this.doc = null;
        } else if (forceDoc) {
          const opts = Object.assign({ _directives: this.directives }, this.options);
          const doc = new Document.Document(void 0, opts);
          if (this.atDirectives)
            this.onError(endOffset, "MISSING_CHAR", "Missing directives-end indicator line");
          doc.range = [0, endOffset, endOffset];
          this.decorate(doc, false);
          yield doc;
        }
      }
    };
    exports.Composer = Composer;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/cst-scalar.js
var require_cst_scalar = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/cst-scalar.js"(exports) {
    "use strict";
    var resolveBlockScalar = require_resolve_block_scalar();
    var resolveFlowScalar = require_resolve_flow_scalar();
    var errors = require_errors();
    var stringifyString = require_stringifyString();
    function resolveAsScalar(token, strict = true, onError) {
      if (token) {
        const _onError = (pos, code, message2) => {
          const offset = typeof pos === "number" ? pos : Array.isArray(pos) ? pos[0] : pos.offset;
          if (onError)
            onError(offset, code, message2);
          else
            throw new errors.YAMLParseError([offset, offset + 1], code, message2);
        };
        switch (token.type) {
          case "scalar":
          case "single-quoted-scalar":
          case "double-quoted-scalar":
            return resolveFlowScalar.resolveFlowScalar(token, strict, _onError);
          case "block-scalar":
            return resolveBlockScalar.resolveBlockScalar({ options: { strict } }, token, _onError);
        }
      }
      return null;
    }
    function createScalarToken(value, context) {
      const { implicitKey = false, indent, inFlow = false, offset = -1, type = "PLAIN" } = context;
      const source = stringifyString.stringifyString({ type, value }, {
        implicitKey,
        indent: indent > 0 ? " ".repeat(indent) : "",
        inFlow,
        options: { blockQuote: true, lineWidth: -1 }
      });
      const end = context.end ?? [
        { type: "newline", offset: -1, indent, source: "\n" }
      ];
      switch (source[0]) {
        case "|":
        case ">": {
          const he = source.indexOf("\n");
          const head = source.substring(0, he);
          const body = source.substring(he + 1) + "\n";
          const props = [
            { type: "block-scalar-header", offset, indent, source: head }
          ];
          if (!addEndtoBlockProps(props, end))
            props.push({ type: "newline", offset: -1, indent, source: "\n" });
          return { type: "block-scalar", offset, indent, props, source: body };
        }
        case '"':
          return { type: "double-quoted-scalar", offset, indent, source, end };
        case "'":
          return { type: "single-quoted-scalar", offset, indent, source, end };
        default:
          return { type: "scalar", offset, indent, source, end };
      }
    }
    function setScalarValue(token, value, context = {}) {
      let { afterKey = false, implicitKey = false, inFlow = false, type } = context;
      let indent = "indent" in token ? token.indent : null;
      if (afterKey && typeof indent === "number")
        indent += 2;
      if (!type)
        switch (token.type) {
          case "single-quoted-scalar":
            type = "QUOTE_SINGLE";
            break;
          case "double-quoted-scalar":
            type = "QUOTE_DOUBLE";
            break;
          case "block-scalar": {
            const header = token.props[0];
            if (header.type !== "block-scalar-header")
              throw new Error("Invalid block scalar header");
            type = header.source[0] === ">" ? "BLOCK_FOLDED" : "BLOCK_LITERAL";
            break;
          }
          default:
            type = "PLAIN";
        }
      const source = stringifyString.stringifyString({ type, value }, {
        implicitKey: implicitKey || indent === null,
        indent: indent !== null && indent > 0 ? " ".repeat(indent) : "",
        inFlow,
        options: { blockQuote: true, lineWidth: -1 }
      });
      switch (source[0]) {
        case "|":
        case ">":
          setBlockScalarValue(token, source);
          break;
        case '"':
          setFlowScalarValue(token, source, "double-quoted-scalar");
          break;
        case "'":
          setFlowScalarValue(token, source, "single-quoted-scalar");
          break;
        default:
          setFlowScalarValue(token, source, "scalar");
      }
    }
    function setBlockScalarValue(token, source) {
      const he = source.indexOf("\n");
      const head = source.substring(0, he);
      const body = source.substring(he + 1) + "\n";
      if (token.type === "block-scalar") {
        const header = token.props[0];
        if (header.type !== "block-scalar-header")
          throw new Error("Invalid block scalar header");
        header.source = head;
        token.source = body;
      } else {
        const { offset } = token;
        const indent = "indent" in token ? token.indent : -1;
        const props = [
          { type: "block-scalar-header", offset, indent, source: head }
        ];
        if (!addEndtoBlockProps(props, "end" in token ? token.end : void 0))
          props.push({ type: "newline", offset: -1, indent, source: "\n" });
        for (const key of Object.keys(token))
          if (key !== "type" && key !== "offset")
            delete token[key];
        Object.assign(token, { type: "block-scalar", indent, props, source: body });
      }
    }
    function addEndtoBlockProps(props, end) {
      if (end)
        for (const st of end)
          switch (st.type) {
            case "space":
            case "comment":
              props.push(st);
              break;
            case "newline":
              props.push(st);
              return true;
          }
      return false;
    }
    function setFlowScalarValue(token, source, type) {
      switch (token.type) {
        case "scalar":
        case "double-quoted-scalar":
        case "single-quoted-scalar":
          token.type = type;
          token.source = source;
          break;
        case "block-scalar": {
          const end = token.props.slice(1);
          let oa = source.length;
          if (token.props[0].type === "block-scalar-header")
            oa -= token.props[0].source.length;
          for (const tok of end)
            tok.offset += oa;
          delete token.props;
          Object.assign(token, { type, source, end });
          break;
        }
        case "block-map":
        case "block-seq": {
          const offset = token.offset + source.length;
          const nl = { type: "newline", offset, indent: token.indent, source: "\n" };
          delete token.items;
          Object.assign(token, { type, source, end: [nl] });
          break;
        }
        default: {
          const indent = "indent" in token ? token.indent : -1;
          const end = "end" in token && Array.isArray(token.end) ? token.end.filter((st) => st.type === "space" || st.type === "comment" || st.type === "newline") : [];
          for (const key of Object.keys(token))
            if (key !== "type" && key !== "offset")
              delete token[key];
          Object.assign(token, { type, indent, source, end });
        }
      }
    }
    exports.createScalarToken = createScalarToken;
    exports.resolveAsScalar = resolveAsScalar;
    exports.setScalarValue = setScalarValue;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/cst-stringify.js
var require_cst_stringify = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/cst-stringify.js"(exports) {
    "use strict";
    var stringify2 = (cst) => "type" in cst ? stringifyToken(cst) : stringifyItem(cst);
    function stringifyToken(token) {
      switch (token.type) {
        case "block-scalar": {
          let res = "";
          for (const tok of token.props)
            res += stringifyToken(tok);
          return res + token.source;
        }
        case "block-map":
        case "block-seq": {
          let res = "";
          for (const item of token.items)
            res += stringifyItem(item);
          return res;
        }
        case "flow-collection": {
          let res = token.start.source;
          for (const item of token.items)
            res += stringifyItem(item);
          for (const st of token.end)
            res += st.source;
          return res;
        }
        case "document": {
          let res = stringifyItem(token);
          if (token.end)
            for (const st of token.end)
              res += st.source;
          return res;
        }
        default: {
          let res = token.source;
          if ("end" in token && token.end)
            for (const st of token.end)
              res += st.source;
          return res;
        }
      }
    }
    function stringifyItem({ start, key, sep: sep3, value }) {
      let res = "";
      for (const st of start)
        res += st.source;
      if (key)
        res += stringifyToken(key);
      if (sep3)
        for (const st of sep3)
          res += st.source;
      if (value)
        res += stringifyToken(value);
      return res;
    }
    exports.stringify = stringify2;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/cst-visit.js
var require_cst_visit = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/cst-visit.js"(exports) {
    "use strict";
    var BREAK = /* @__PURE__ */ Symbol("break visit");
    var SKIP = /* @__PURE__ */ Symbol("skip children");
    var REMOVE = /* @__PURE__ */ Symbol("remove item");
    function visit(cst, visitor) {
      if ("type" in cst && cst.type === "document")
        cst = { start: cst.start, value: cst.value };
      _visit(Object.freeze([]), cst, visitor);
    }
    visit.BREAK = BREAK;
    visit.SKIP = SKIP;
    visit.REMOVE = REMOVE;
    visit.itemAtPath = (cst, path13) => {
      let item = cst;
      for (const [field, index] of path13) {
        const tok = item?.[field];
        if (tok && "items" in tok) {
          item = tok.items[index];
        } else
          return void 0;
      }
      return item;
    };
    visit.parentCollection = (cst, path13) => {
      const parent = visit.itemAtPath(cst, path13.slice(0, -1));
      const field = path13[path13.length - 1][0];
      const coll = parent?.[field];
      if (coll && "items" in coll)
        return coll;
      throw new Error("Parent collection not found");
    };
    function _visit(path13, item, visitor) {
      let ctrl = visitor(item, path13);
      if (typeof ctrl === "symbol")
        return ctrl;
      for (const field of ["key", "value"]) {
        const token = item[field];
        if (token && "items" in token) {
          for (let i = 0; i < token.items.length; ++i) {
            const ci = _visit(Object.freeze(path13.concat([[field, i]])), token.items[i], visitor);
            if (typeof ci === "number")
              i = ci - 1;
            else if (ci === BREAK)
              return BREAK;
            else if (ci === REMOVE) {
              token.items.splice(i, 1);
              i -= 1;
            }
          }
          if (typeof ctrl === "function" && field === "key")
            ctrl = ctrl(item, path13);
        }
      }
      return typeof ctrl === "function" ? ctrl(item, path13) : ctrl;
    }
    exports.visit = visit;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/cst.js
var require_cst = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/cst.js"(exports) {
    "use strict";
    var cstScalar = require_cst_scalar();
    var cstStringify = require_cst_stringify();
    var cstVisit = require_cst_visit();
    var BOM = "\uFEFF";
    var DOCUMENT = "";
    var FLOW_END = "";
    var SCALAR = "";
    var isCollection = (token) => !!token && "items" in token;
    var isScalar = (token) => !!token && (token.type === "scalar" || token.type === "single-quoted-scalar" || token.type === "double-quoted-scalar" || token.type === "block-scalar");
    function prettyToken(token) {
      switch (token) {
        case BOM:
          return "<BOM>";
        case DOCUMENT:
          return "<DOC>";
        case FLOW_END:
          return "<FLOW_END>";
        case SCALAR:
          return "<SCALAR>";
        default:
          return JSON.stringify(token);
      }
    }
    function tokenType(source) {
      switch (source) {
        case BOM:
          return "byte-order-mark";
        case DOCUMENT:
          return "doc-mode";
        case FLOW_END:
          return "flow-error-end";
        case SCALAR:
          return "scalar";
        case "---":
          return "doc-start";
        case "...":
          return "doc-end";
        case "":
        case "\n":
        case "\r\n":
          return "newline";
        case "-":
          return "seq-item-ind";
        case "?":
          return "explicit-key-ind";
        case ":":
          return "map-value-ind";
        case "{":
          return "flow-map-start";
        case "}":
          return "flow-map-end";
        case "[":
          return "flow-seq-start";
        case "]":
          return "flow-seq-end";
        case ",":
          return "comma";
      }
      switch (source[0]) {
        case " ":
        case "	":
          return "space";
        case "#":
          return "comment";
        case "%":
          return "directive-line";
        case "*":
          return "alias";
        case "&":
          return "anchor";
        case "!":
          return "tag";
        case "'":
          return "single-quoted-scalar";
        case '"':
          return "double-quoted-scalar";
        case "|":
        case ">":
          return "block-scalar-header";
      }
      return null;
    }
    exports.createScalarToken = cstScalar.createScalarToken;
    exports.resolveAsScalar = cstScalar.resolveAsScalar;
    exports.setScalarValue = cstScalar.setScalarValue;
    exports.stringify = cstStringify.stringify;
    exports.visit = cstVisit.visit;
    exports.BOM = BOM;
    exports.DOCUMENT = DOCUMENT;
    exports.FLOW_END = FLOW_END;
    exports.SCALAR = SCALAR;
    exports.isCollection = isCollection;
    exports.isScalar = isScalar;
    exports.prettyToken = prettyToken;
    exports.tokenType = tokenType;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/lexer.js
var require_lexer = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/lexer.js"(exports) {
    "use strict";
    var cst = require_cst();
    function isEmpty(ch) {
      switch (ch) {
        case void 0:
        case " ":
        case "\n":
        case "\r":
        case "	":
          return true;
        default:
          return false;
      }
    }
    var hexDigits = new Set("0123456789ABCDEFabcdef");
    var tagChars = new Set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-#;/?:@&=+$_.!~*'()");
    var flowIndicatorChars = new Set(",[]{}");
    var invalidAnchorChars = new Set(" ,[]{}\n\r	");
    var isNotAnchorChar = (ch) => !ch || invalidAnchorChars.has(ch);
    var Lexer = class {
      constructor() {
        this.atEnd = false;
        this.blockScalarIndent = -1;
        this.blockScalarKeep = false;
        this.buffer = "";
        this.flowKey = false;
        this.flowLevel = 0;
        this.indentNext = 0;
        this.indentValue = 0;
        this.lineEndPos = null;
        this.next = null;
        this.pos = 0;
      }
      /**
       * Generate YAML tokens from the `source` string. If `incomplete`,
       * a part of the last line may be left as a buffer for the next call.
       *
       * @returns A generator of lexical tokens
       */
      *lex(source, incomplete = false) {
        if (source) {
          if (typeof source !== "string")
            throw TypeError("source is not a string");
          this.buffer = this.buffer ? this.buffer + source : source;
          this.lineEndPos = null;
        }
        this.atEnd = !incomplete;
        let next = this.next ?? "stream";
        while (next && (incomplete || this.hasChars(1)))
          next = yield* this.parseNext(next);
      }
      atLineEnd() {
        let i = this.pos;
        let ch = this.buffer[i];
        while (ch === " " || ch === "	")
          ch = this.buffer[++i];
        if (!ch || ch === "#" || ch === "\n")
          return true;
        if (ch === "\r")
          return this.buffer[i + 1] === "\n";
        return false;
      }
      charAt(n) {
        return this.buffer[this.pos + n];
      }
      continueScalar(offset) {
        let ch = this.buffer[offset];
        if (this.indentNext > 0) {
          let indent = 0;
          while (ch === " ")
            ch = this.buffer[++indent + offset];
          if (ch === "\r") {
            const next = this.buffer[indent + offset + 1];
            if (next === "\n" || !next && !this.atEnd)
              return offset + indent + 1;
          }
          return ch === "\n" || indent >= this.indentNext || !ch && !this.atEnd ? offset + indent : -1;
        }
        if (ch === "-" || ch === ".") {
          const dt = this.buffer.substr(offset, 3);
          if ((dt === "---" || dt === "...") && isEmpty(this.buffer[offset + 3]))
            return -1;
        }
        return offset;
      }
      getLine() {
        let end = this.lineEndPos;
        if (typeof end !== "number" || end !== -1 && end < this.pos) {
          end = this.buffer.indexOf("\n", this.pos);
          this.lineEndPos = end;
        }
        if (end === -1)
          return this.atEnd ? this.buffer.substring(this.pos) : null;
        if (this.buffer[end - 1] === "\r")
          end -= 1;
        return this.buffer.substring(this.pos, end);
      }
      hasChars(n) {
        return this.pos + n <= this.buffer.length;
      }
      setNext(state) {
        this.buffer = this.buffer.substring(this.pos);
        this.pos = 0;
        this.lineEndPos = null;
        this.next = state;
        return null;
      }
      peek(n) {
        return this.buffer.substr(this.pos, n);
      }
      *parseNext(next) {
        switch (next) {
          case "stream":
            return yield* this.parseStream();
          case "line-start":
            return yield* this.parseLineStart();
          case "block-start":
            return yield* this.parseBlockStart();
          case "doc":
            return yield* this.parseDocument();
          case "flow":
            return yield* this.parseFlowCollection();
          case "quoted-scalar":
            return yield* this.parseQuotedScalar();
          case "block-scalar":
            return yield* this.parseBlockScalar();
          case "plain-scalar":
            return yield* this.parsePlainScalar();
        }
      }
      *parseStream() {
        let line = this.getLine();
        if (line === null)
          return this.setNext("stream");
        if (line[0] === cst.BOM) {
          yield* this.pushCount(1);
          line = line.substring(1);
        }
        if (line[0] === "%") {
          let dirEnd = line.length;
          let cs = line.indexOf("#");
          while (cs !== -1) {
            const ch = line[cs - 1];
            if (ch === " " || ch === "	") {
              dirEnd = cs - 1;
              break;
            } else {
              cs = line.indexOf("#", cs + 1);
            }
          }
          while (true) {
            const ch = line[dirEnd - 1];
            if (ch === " " || ch === "	")
              dirEnd -= 1;
            else
              break;
          }
          const n = (yield* this.pushCount(dirEnd)) + (yield* this.pushSpaces(true));
          yield* this.pushCount(line.length - n);
          this.pushNewline();
          return "stream";
        }
        if (this.atLineEnd()) {
          const sp = yield* this.pushSpaces(true);
          yield* this.pushCount(line.length - sp);
          yield* this.pushNewline();
          return "stream";
        }
        yield cst.DOCUMENT;
        return yield* this.parseLineStart();
      }
      *parseLineStart() {
        const ch = this.charAt(0);
        if (!ch && !this.atEnd)
          return this.setNext("line-start");
        if (ch === "-" || ch === ".") {
          if (!this.atEnd && !this.hasChars(4))
            return this.setNext("line-start");
          const s = this.peek(3);
          if ((s === "---" || s === "...") && isEmpty(this.charAt(3))) {
            yield* this.pushCount(3);
            this.indentValue = 0;
            this.indentNext = 0;
            return s === "---" ? "doc" : "stream";
          }
        }
        this.indentValue = yield* this.pushSpaces(false);
        if (this.indentNext > this.indentValue && !isEmpty(this.charAt(1)))
          this.indentNext = this.indentValue;
        return yield* this.parseBlockStart();
      }
      *parseBlockStart() {
        const [ch0, ch1] = this.peek(2);
        if (!ch1 && !this.atEnd)
          return this.setNext("block-start");
        if ((ch0 === "-" || ch0 === "?" || ch0 === ":") && isEmpty(ch1)) {
          const n = (yield* this.pushCount(1)) + (yield* this.pushSpaces(true));
          this.indentNext = this.indentValue + 1;
          this.indentValue += n;
          return "block-start";
        }
        return "doc";
      }
      *parseDocument() {
        yield* this.pushSpaces(true);
        const line = this.getLine();
        if (line === null)
          return this.setNext("doc");
        let n = yield* this.pushIndicators();
        switch (line[n]) {
          case "#":
            yield* this.pushCount(line.length - n);
          // fallthrough
          case void 0:
            yield* this.pushNewline();
            return yield* this.parseLineStart();
          case "{":
          case "[":
            yield* this.pushCount(1);
            this.flowKey = false;
            this.flowLevel = 1;
            return "flow";
          case "}":
          case "]":
            yield* this.pushCount(1);
            return "doc";
          case "*":
            yield* this.pushUntil(isNotAnchorChar);
            return "doc";
          case '"':
          case "'":
            return yield* this.parseQuotedScalar();
          case "|":
          case ">":
            n += yield* this.parseBlockScalarHeader();
            n += yield* this.pushSpaces(true);
            yield* this.pushCount(line.length - n);
            yield* this.pushNewline();
            return yield* this.parseBlockScalar();
          default:
            return yield* this.parsePlainScalar();
        }
      }
      *parseFlowCollection() {
        let nl, sp;
        let indent = -1;
        do {
          nl = yield* this.pushNewline();
          if (nl > 0) {
            sp = yield* this.pushSpaces(false);
            this.indentValue = indent = sp;
          } else {
            sp = 0;
          }
          sp += yield* this.pushSpaces(true);
        } while (nl + sp > 0);
        const line = this.getLine();
        if (line === null)
          return this.setNext("flow");
        if (indent !== -1 && indent < this.indentNext && line[0] !== "#" || indent === 0 && (line.startsWith("---") || line.startsWith("...")) && isEmpty(line[3])) {
          const atFlowEndMarker = indent === this.indentNext - 1 && this.flowLevel === 1 && (line[0] === "]" || line[0] === "}");
          if (!atFlowEndMarker) {
            this.flowLevel = 0;
            yield cst.FLOW_END;
            return yield* this.parseLineStart();
          }
        }
        let n = 0;
        while (line[n] === ",") {
          n += yield* this.pushCount(1);
          n += yield* this.pushSpaces(true);
          this.flowKey = false;
        }
        n += yield* this.pushIndicators();
        switch (line[n]) {
          case void 0:
            return "flow";
          case "#":
            yield* this.pushCount(line.length - n);
            return "flow";
          case "{":
          case "[":
            yield* this.pushCount(1);
            this.flowKey = false;
            this.flowLevel += 1;
            return "flow";
          case "}":
          case "]":
            yield* this.pushCount(1);
            this.flowKey = true;
            this.flowLevel -= 1;
            return this.flowLevel ? "flow" : "doc";
          case "*":
            yield* this.pushUntil(isNotAnchorChar);
            return "flow";
          case '"':
          case "'":
            this.flowKey = true;
            return yield* this.parseQuotedScalar();
          case ":": {
            const next = this.charAt(1);
            if (this.flowKey || isEmpty(next) || next === ",") {
              this.flowKey = false;
              yield* this.pushCount(1);
              yield* this.pushSpaces(true);
              return "flow";
            }
          }
          // fallthrough
          default:
            this.flowKey = false;
            return yield* this.parsePlainScalar();
        }
      }
      *parseQuotedScalar() {
        const quote = this.charAt(0);
        let end = this.buffer.indexOf(quote, this.pos + 1);
        if (quote === "'") {
          while (end !== -1 && this.buffer[end + 1] === "'")
            end = this.buffer.indexOf("'", end + 2);
        } else {
          while (end !== -1) {
            let n = 0;
            while (this.buffer[end - 1 - n] === "\\")
              n += 1;
            if (n % 2 === 0)
              break;
            end = this.buffer.indexOf('"', end + 1);
          }
        }
        const qb = this.buffer.substring(0, end);
        let nl = qb.indexOf("\n", this.pos);
        if (nl !== -1) {
          while (nl !== -1) {
            const cs = this.continueScalar(nl + 1);
            if (cs === -1)
              break;
            nl = qb.indexOf("\n", cs);
          }
          if (nl !== -1) {
            end = nl - (qb[nl - 1] === "\r" ? 2 : 1);
          }
        }
        if (end === -1) {
          if (!this.atEnd)
            return this.setNext("quoted-scalar");
          end = this.buffer.length;
        }
        yield* this.pushToIndex(end + 1, false);
        return this.flowLevel ? "flow" : "doc";
      }
      *parseBlockScalarHeader() {
        this.blockScalarIndent = -1;
        this.blockScalarKeep = false;
        let i = this.pos;
        while (true) {
          const ch = this.buffer[++i];
          if (ch === "+")
            this.blockScalarKeep = true;
          else if (ch > "0" && ch <= "9")
            this.blockScalarIndent = Number(ch) - 1;
          else if (ch !== "-")
            break;
        }
        return yield* this.pushUntil((ch) => isEmpty(ch) || ch === "#");
      }
      *parseBlockScalar() {
        let nl = this.pos - 1;
        let indent = 0;
        let ch;
        loop: for (let i2 = this.pos; ch = this.buffer[i2]; ++i2) {
          switch (ch) {
            case " ":
              indent += 1;
              break;
            case "\n":
              nl = i2;
              indent = 0;
              break;
            case "\r": {
              const next = this.buffer[i2 + 1];
              if (!next && !this.atEnd)
                return this.setNext("block-scalar");
              if (next === "\n")
                break;
            }
            // fallthrough
            default:
              break loop;
          }
        }
        if (!ch && !this.atEnd)
          return this.setNext("block-scalar");
        if (indent >= this.indentNext) {
          if (this.blockScalarIndent === -1)
            this.indentNext = indent;
          else {
            this.indentNext = this.blockScalarIndent + (this.indentNext === 0 ? 1 : this.indentNext);
          }
          do {
            const cs = this.continueScalar(nl + 1);
            if (cs === -1)
              break;
            nl = this.buffer.indexOf("\n", cs);
          } while (nl !== -1);
          if (nl === -1) {
            if (!this.atEnd)
              return this.setNext("block-scalar");
            nl = this.buffer.length;
          }
        }
        let i = nl + 1;
        ch = this.buffer[i];
        while (ch === " ")
          ch = this.buffer[++i];
        if (ch === "	") {
          while (ch === "	" || ch === " " || ch === "\r" || ch === "\n")
            ch = this.buffer[++i];
          nl = i - 1;
        } else if (!this.blockScalarKeep) {
          do {
            let i2 = nl - 1;
            let ch2 = this.buffer[i2];
            if (ch2 === "\r")
              ch2 = this.buffer[--i2];
            const lastChar = i2;
            while (ch2 === " ")
              ch2 = this.buffer[--i2];
            if (ch2 === "\n" && i2 >= this.pos && i2 + 1 + indent > lastChar)
              nl = i2;
            else
              break;
          } while (true);
        }
        yield cst.SCALAR;
        yield* this.pushToIndex(nl + 1, true);
        return yield* this.parseLineStart();
      }
      *parsePlainScalar() {
        const inFlow = this.flowLevel > 0;
        let end = this.pos - 1;
        let i = this.pos - 1;
        let ch;
        while (ch = this.buffer[++i]) {
          if (ch === ":") {
            const next = this.buffer[i + 1];
            if (isEmpty(next) || inFlow && flowIndicatorChars.has(next))
              break;
            end = i;
          } else if (isEmpty(ch)) {
            let next = this.buffer[i + 1];
            if (ch === "\r") {
              if (next === "\n") {
                i += 1;
                ch = "\n";
                next = this.buffer[i + 1];
              } else
                end = i;
            }
            if (next === "#" || inFlow && flowIndicatorChars.has(next))
              break;
            if (ch === "\n") {
              const cs = this.continueScalar(i + 1);
              if (cs === -1)
                break;
              i = Math.max(i, cs - 2);
            }
          } else {
            if (inFlow && flowIndicatorChars.has(ch))
              break;
            end = i;
          }
        }
        if (!ch && !this.atEnd)
          return this.setNext("plain-scalar");
        yield cst.SCALAR;
        yield* this.pushToIndex(end + 1, true);
        return inFlow ? "flow" : "doc";
      }
      *pushCount(n) {
        if (n > 0) {
          yield this.buffer.substr(this.pos, n);
          this.pos += n;
          return n;
        }
        return 0;
      }
      *pushToIndex(i, allowEmpty) {
        const s = this.buffer.slice(this.pos, i);
        if (s) {
          yield s;
          this.pos += s.length;
          return s.length;
        } else if (allowEmpty)
          yield "";
        return 0;
      }
      *pushIndicators() {
        let n = 0;
        loop: while (true) {
          switch (this.charAt(0)) {
            case "!":
              n += yield* this.pushTag();
              n += yield* this.pushSpaces(true);
              continue loop;
            case "&":
              n += yield* this.pushUntil(isNotAnchorChar);
              n += yield* this.pushSpaces(true);
              continue loop;
            case "-":
            // this is an error
            case "?":
            // this is an error outside flow collections
            case ":": {
              const inFlow = this.flowLevel > 0;
              const ch1 = this.charAt(1);
              if (isEmpty(ch1) || inFlow && flowIndicatorChars.has(ch1)) {
                if (!inFlow)
                  this.indentNext = this.indentValue + 1;
                else if (this.flowKey)
                  this.flowKey = false;
                n += yield* this.pushCount(1);
                n += yield* this.pushSpaces(true);
                continue loop;
              }
            }
          }
          break loop;
        }
        return n;
      }
      *pushTag() {
        if (this.charAt(1) === "<") {
          let i = this.pos + 2;
          let ch = this.buffer[i];
          while (!isEmpty(ch) && ch !== ">")
            ch = this.buffer[++i];
          return yield* this.pushToIndex(ch === ">" ? i + 1 : i, false);
        } else {
          let i = this.pos + 1;
          let ch = this.buffer[i];
          while (ch) {
            if (tagChars.has(ch))
              ch = this.buffer[++i];
            else if (ch === "%" && hexDigits.has(this.buffer[i + 1]) && hexDigits.has(this.buffer[i + 2])) {
              ch = this.buffer[i += 3];
            } else
              break;
          }
          return yield* this.pushToIndex(i, false);
        }
      }
      *pushNewline() {
        const ch = this.buffer[this.pos];
        if (ch === "\n")
          return yield* this.pushCount(1);
        else if (ch === "\r" && this.charAt(1) === "\n")
          return yield* this.pushCount(2);
        else
          return 0;
      }
      *pushSpaces(allowTabs) {
        let i = this.pos - 1;
        let ch;
        do {
          ch = this.buffer[++i];
        } while (ch === " " || allowTabs && ch === "	");
        const n = i - this.pos;
        if (n > 0) {
          yield this.buffer.substr(this.pos, n);
          this.pos = i;
        }
        return n;
      }
      *pushUntil(test) {
        let i = this.pos;
        let ch = this.buffer[i];
        while (!test(ch))
          ch = this.buffer[++i];
        return yield* this.pushToIndex(i, false);
      }
    };
    exports.Lexer = Lexer;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/line-counter.js
var require_line_counter = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/line-counter.js"(exports) {
    "use strict";
    var LineCounter = class {
      constructor() {
        this.lineStarts = [];
        this.addNewLine = (offset) => this.lineStarts.push(offset);
        this.linePos = (offset) => {
          let low = 0;
          let high = this.lineStarts.length;
          while (low < high) {
            const mid = low + high >> 1;
            if (this.lineStarts[mid] < offset)
              low = mid + 1;
            else
              high = mid;
          }
          if (this.lineStarts[low] === offset)
            return { line: low + 1, col: 1 };
          if (low === 0)
            return { line: 0, col: offset };
          const start = this.lineStarts[low - 1];
          return { line: low, col: offset - start + 1 };
        };
      }
    };
    exports.LineCounter = LineCounter;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/parser.js
var require_parser = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/parse/parser.js"(exports) {
    "use strict";
    var node_process = __require("process");
    var cst = require_cst();
    var lexer = require_lexer();
    function includesToken(list, type) {
      for (let i = 0; i < list.length; ++i)
        if (list[i].type === type)
          return true;
      return false;
    }
    function findNonEmptyIndex(list) {
      for (let i = 0; i < list.length; ++i) {
        switch (list[i].type) {
          case "space":
          case "comment":
          case "newline":
            break;
          default:
            return i;
        }
      }
      return -1;
    }
    function isFlowToken(token) {
      switch (token?.type) {
        case "alias":
        case "scalar":
        case "single-quoted-scalar":
        case "double-quoted-scalar":
        case "flow-collection":
          return true;
        default:
          return false;
      }
    }
    function getPrevProps(parent) {
      switch (parent.type) {
        case "document":
          return parent.start;
        case "block-map": {
          const it = parent.items[parent.items.length - 1];
          return it.sep ?? it.start;
        }
        case "block-seq":
          return parent.items[parent.items.length - 1].start;
        /* istanbul ignore next should not happen */
        default:
          return [];
      }
    }
    function getFirstKeyStartProps(prev) {
      if (prev.length === 0)
        return [];
      let i = prev.length;
      loop: while (--i >= 0) {
        switch (prev[i].type) {
          case "doc-start":
          case "explicit-key-ind":
          case "map-value-ind":
          case "seq-item-ind":
          case "newline":
            break loop;
        }
      }
      while (prev[++i]?.type === "space") {
      }
      return prev.splice(i, prev.length);
    }
    function arrayPushArray(target, source) {
      if (source.length < 1e5)
        Array.prototype.push.apply(target, source);
      else
        for (let i = 0; i < source.length; ++i)
          target.push(source[i]);
    }
    function fixFlowSeqItems(fc) {
      if (fc.start.type === "flow-seq-start") {
        for (const it of fc.items) {
          if (it.sep && !it.value && !includesToken(it.start, "explicit-key-ind") && !includesToken(it.sep, "map-value-ind")) {
            if (it.key)
              it.value = it.key;
            delete it.key;
            if (isFlowToken(it.value)) {
              if (it.value.end)
                arrayPushArray(it.value.end, it.sep);
              else
                it.value.end = it.sep;
            } else
              arrayPushArray(it.start, it.sep);
            delete it.sep;
          }
        }
      }
    }
    var Parser = class {
      /**
       * @param onNewLine - If defined, called separately with the start position of
       *   each new line (in `parse()`, including the start of input).
       */
      constructor(onNewLine) {
        this.atNewLine = true;
        this.atScalar = false;
        this.indent = 0;
        this.offset = 0;
        this.onKeyLine = false;
        this.stack = [];
        this.source = "";
        this.type = "";
        this.lexer = new lexer.Lexer();
        this.onNewLine = onNewLine;
      }
      /**
       * Parse `source` as a YAML stream.
       * If `incomplete`, a part of the last line may be left as a buffer for the next call.
       *
       * Errors are not thrown, but yielded as `{ type: 'error', message }` tokens.
       *
       * @returns A generator of tokens representing each directive, document, and other structure.
       */
      *parse(source, incomplete = false) {
        if (this.onNewLine && this.offset === 0)
          this.onNewLine(0);
        for (const lexeme of this.lexer.lex(source, incomplete))
          yield* this.next(lexeme);
        if (!incomplete)
          yield* this.end();
      }
      /**
       * Advance the parser by the `source` of one lexical token.
       */
      *next(source) {
        this.source = source;
        if (node_process.env.LOG_TOKENS)
          console.log("|", cst.prettyToken(source));
        if (this.atScalar) {
          this.atScalar = false;
          yield* this.step();
          this.offset += source.length;
          return;
        }
        const type = cst.tokenType(source);
        if (!type) {
          const message2 = `Not a YAML token: ${source}`;
          yield* this.pop({ type: "error", offset: this.offset, message: message2, source });
          this.offset += source.length;
        } else if (type === "scalar") {
          this.atNewLine = false;
          this.atScalar = true;
          this.type = "scalar";
        } else {
          this.type = type;
          yield* this.step();
          switch (type) {
            case "newline":
              this.atNewLine = true;
              this.indent = 0;
              if (this.onNewLine)
                this.onNewLine(this.offset + source.length);
              break;
            case "space":
              if (this.atNewLine && source[0] === " ")
                this.indent += source.length;
              break;
            case "explicit-key-ind":
            case "map-value-ind":
            case "seq-item-ind":
              if (this.atNewLine)
                this.indent += source.length;
              break;
            case "doc-mode":
            case "flow-error-end":
              return;
            default:
              this.atNewLine = false;
          }
          this.offset += source.length;
        }
      }
      /** Call at end of input to push out any remaining constructions */
      *end() {
        while (this.stack.length > 0)
          yield* this.pop();
      }
      get sourceToken() {
        const st = {
          type: this.type,
          offset: this.offset,
          indent: this.indent,
          source: this.source
        };
        return st;
      }
      *step() {
        const top = this.peek(1);
        if (this.type === "doc-end" && top?.type !== "doc-end") {
          while (this.stack.length > 0)
            yield* this.pop();
          this.stack.push({
            type: "doc-end",
            offset: this.offset,
            source: this.source
          });
          return;
        }
        if (!top)
          return yield* this.stream();
        switch (top.type) {
          case "document":
            return yield* this.document(top);
          case "alias":
          case "scalar":
          case "single-quoted-scalar":
          case "double-quoted-scalar":
            return yield* this.scalar(top);
          case "block-scalar":
            return yield* this.blockScalar(top);
          case "block-map":
            return yield* this.blockMap(top);
          case "block-seq":
            return yield* this.blockSequence(top);
          case "flow-collection":
            return yield* this.flowCollection(top);
          case "doc-end":
            return yield* this.documentEnd(top);
        }
        yield* this.pop();
      }
      peek(n) {
        return this.stack[this.stack.length - n];
      }
      *pop(error) {
        const token = error ?? this.stack.pop();
        if (!token) {
          const message2 = "Tried to pop an empty stack";
          yield { type: "error", offset: this.offset, source: "", message: message2 };
        } else if (this.stack.length === 0) {
          yield token;
        } else {
          const top = this.peek(1);
          if (token.type === "block-scalar") {
            token.indent = "indent" in top ? top.indent : 0;
          } else if (token.type === "flow-collection" && top.type === "document") {
            token.indent = 0;
          }
          if (token.type === "flow-collection")
            fixFlowSeqItems(token);
          switch (top.type) {
            case "document":
              top.value = token;
              break;
            case "block-scalar":
              top.props.push(token);
              break;
            case "block-map": {
              const it = top.items[top.items.length - 1];
              if (it.value) {
                top.items.push({ start: [], key: token, sep: [] });
                this.onKeyLine = true;
                return;
              } else if (it.sep) {
                it.value = token;
              } else {
                Object.assign(it, { key: token, sep: [] });
                this.onKeyLine = !it.explicitKey;
                return;
              }
              break;
            }
            case "block-seq": {
              const it = top.items[top.items.length - 1];
              if (it.value)
                top.items.push({ start: [], value: token });
              else
                it.value = token;
              break;
            }
            case "flow-collection": {
              const it = top.items[top.items.length - 1];
              if (!it || it.value)
                top.items.push({ start: [], key: token, sep: [] });
              else if (it.sep)
                it.value = token;
              else
                Object.assign(it, { key: token, sep: [] });
              return;
            }
            /* istanbul ignore next should not happen */
            default:
              yield* this.pop();
              yield* this.pop(token);
          }
          if ((top.type === "document" || top.type === "block-map" || top.type === "block-seq") && (token.type === "block-map" || token.type === "block-seq")) {
            const last = token.items[token.items.length - 1];
            if (last && !last.sep && !last.value && last.start.length > 0 && findNonEmptyIndex(last.start) === -1 && (token.indent === 0 || last.start.every((st) => st.type !== "comment" || st.indent < token.indent))) {
              if (top.type === "document")
                top.end = last.start;
              else
                top.items.push({ start: last.start });
              token.items.splice(-1, 1);
            }
          }
        }
      }
      *stream() {
        switch (this.type) {
          case "directive-line":
            yield { type: "directive", offset: this.offset, source: this.source };
            return;
          case "byte-order-mark":
          case "space":
          case "comment":
          case "newline":
            yield this.sourceToken;
            return;
          case "doc-mode":
          case "doc-start": {
            const doc = {
              type: "document",
              offset: this.offset,
              start: []
            };
            if (this.type === "doc-start")
              doc.start.push(this.sourceToken);
            this.stack.push(doc);
            return;
          }
        }
        yield {
          type: "error",
          offset: this.offset,
          message: `Unexpected ${this.type} token in YAML stream`,
          source: this.source
        };
      }
      *document(doc) {
        if (doc.value)
          return yield* this.lineEnd(doc);
        switch (this.type) {
          case "doc-start": {
            if (findNonEmptyIndex(doc.start) !== -1) {
              yield* this.pop();
              yield* this.step();
            } else
              doc.start.push(this.sourceToken);
            return;
          }
          case "anchor":
          case "tag":
          case "space":
          case "comment":
          case "newline":
            doc.start.push(this.sourceToken);
            return;
        }
        const bv = this.startBlockValue(doc);
        if (bv)
          this.stack.push(bv);
        else {
          yield {
            type: "error",
            offset: this.offset,
            message: `Unexpected ${this.type} token in YAML document`,
            source: this.source
          };
        }
      }
      *scalar(scalar) {
        if (this.type === "map-value-ind") {
          const prev = getPrevProps(this.peek(2));
          const start = getFirstKeyStartProps(prev);
          let sep3;
          if (scalar.end) {
            sep3 = scalar.end;
            sep3.push(this.sourceToken);
            delete scalar.end;
          } else
            sep3 = [this.sourceToken];
          const map = {
            type: "block-map",
            offset: scalar.offset,
            indent: scalar.indent,
            items: [{ start, key: scalar, sep: sep3 }]
          };
          this.onKeyLine = true;
          this.stack[this.stack.length - 1] = map;
        } else
          yield* this.lineEnd(scalar);
      }
      *blockScalar(scalar) {
        switch (this.type) {
          case "space":
          case "comment":
          case "newline":
            scalar.props.push(this.sourceToken);
            return;
          case "scalar":
            scalar.source = this.source;
            this.atNewLine = true;
            this.indent = 0;
            if (this.onNewLine) {
              let nl = this.source.indexOf("\n") + 1;
              while (nl !== 0) {
                this.onNewLine(this.offset + nl);
                nl = this.source.indexOf("\n", nl) + 1;
              }
            }
            yield* this.pop();
            break;
          /* istanbul ignore next should not happen */
          default:
            yield* this.pop();
            yield* this.step();
        }
      }
      *blockMap(map) {
        const it = map.items[map.items.length - 1];
        switch (this.type) {
          case "newline":
            this.onKeyLine = false;
            if (it.value) {
              const end = "end" in it.value ? it.value.end : void 0;
              const last = Array.isArray(end) ? end[end.length - 1] : void 0;
              if (last?.type === "comment")
                end?.push(this.sourceToken);
              else
                map.items.push({ start: [this.sourceToken] });
            } else if (it.sep) {
              it.sep.push(this.sourceToken);
            } else {
              it.start.push(this.sourceToken);
            }
            return;
          case "space":
          case "comment":
            if (it.value) {
              map.items.push({ start: [this.sourceToken] });
            } else if (it.sep) {
              it.sep.push(this.sourceToken);
            } else {
              if (this.atIndentedComment(it.start, map.indent)) {
                const prev = map.items[map.items.length - 2];
                const end = prev?.value?.end;
                if (Array.isArray(end)) {
                  arrayPushArray(end, it.start);
                  end.push(this.sourceToken);
                  map.items.pop();
                  return;
                }
              }
              it.start.push(this.sourceToken);
            }
            return;
        }
        if (this.indent >= map.indent) {
          const atMapIndent = !this.onKeyLine && this.indent === map.indent;
          const atNextItem = atMapIndent && (it.sep || it.explicitKey) && this.type !== "seq-item-ind";
          let start = [];
          if (atNextItem && it.sep && !it.value) {
            const nl = [];
            for (let i = 0; i < it.sep.length; ++i) {
              const st = it.sep[i];
              switch (st.type) {
                case "newline":
                  nl.push(i);
                  break;
                case "space":
                  break;
                case "comment":
                  if (st.indent > map.indent)
                    nl.length = 0;
                  break;
                default:
                  nl.length = 0;
              }
            }
            if (nl.length >= 2)
              start = it.sep.splice(nl[1]);
          }
          switch (this.type) {
            case "anchor":
            case "tag":
              if (atNextItem || it.value) {
                start.push(this.sourceToken);
                map.items.push({ start });
                this.onKeyLine = true;
              } else if (it.sep) {
                it.sep.push(this.sourceToken);
              } else {
                it.start.push(this.sourceToken);
              }
              return;
            case "explicit-key-ind":
              if (!it.sep && !it.explicitKey) {
                it.start.push(this.sourceToken);
                it.explicitKey = true;
              } else if (atNextItem || it.value) {
                start.push(this.sourceToken);
                map.items.push({ start, explicitKey: true });
              } else {
                this.stack.push({
                  type: "block-map",
                  offset: this.offset,
                  indent: this.indent,
                  items: [{ start: [this.sourceToken], explicitKey: true }]
                });
              }
              this.onKeyLine = true;
              return;
            case "map-value-ind":
              if (it.explicitKey) {
                if (!it.sep) {
                  if (includesToken(it.start, "newline")) {
                    Object.assign(it, { key: null, sep: [this.sourceToken] });
                  } else {
                    const start2 = getFirstKeyStartProps(it.start);
                    this.stack.push({
                      type: "block-map",
                      offset: this.offset,
                      indent: this.indent,
                      items: [{ start: start2, key: null, sep: [this.sourceToken] }]
                    });
                  }
                } else if (it.value) {
                  map.items.push({ start: [], key: null, sep: [this.sourceToken] });
                } else if (includesToken(it.sep, "map-value-ind")) {
                  this.stack.push({
                    type: "block-map",
                    offset: this.offset,
                    indent: this.indent,
                    items: [{ start, key: null, sep: [this.sourceToken] }]
                  });
                } else if (isFlowToken(it.key) && !includesToken(it.sep, "newline")) {
                  const start2 = getFirstKeyStartProps(it.start);
                  const key = it.key;
                  const sep3 = it.sep;
                  sep3.push(this.sourceToken);
                  delete it.key;
                  delete it.sep;
                  this.stack.push({
                    type: "block-map",
                    offset: this.offset,
                    indent: this.indent,
                    items: [{ start: start2, key, sep: sep3 }]
                  });
                } else if (start.length > 0) {
                  it.sep = it.sep.concat(start, this.sourceToken);
                } else {
                  it.sep.push(this.sourceToken);
                }
              } else {
                if (!it.sep) {
                  Object.assign(it, { key: null, sep: [this.sourceToken] });
                } else if (it.value || atNextItem) {
                  map.items.push({ start, key: null, sep: [this.sourceToken] });
                } else if (includesToken(it.sep, "map-value-ind")) {
                  this.stack.push({
                    type: "block-map",
                    offset: this.offset,
                    indent: this.indent,
                    items: [{ start: [], key: null, sep: [this.sourceToken] }]
                  });
                } else {
                  it.sep.push(this.sourceToken);
                }
              }
              this.onKeyLine = true;
              return;
            case "alias":
            case "scalar":
            case "single-quoted-scalar":
            case "double-quoted-scalar": {
              const fs7 = this.flowScalar(this.type);
              if (atNextItem || it.value) {
                map.items.push({ start, key: fs7, sep: [] });
                this.onKeyLine = true;
              } else if (it.sep) {
                this.stack.push(fs7);
              } else {
                Object.assign(it, { key: fs7, sep: [] });
                this.onKeyLine = true;
              }
              return;
            }
            default: {
              const bv = this.startBlockValue(map);
              if (bv) {
                if (bv.type === "block-seq") {
                  if (!it.explicitKey && it.sep && !includesToken(it.sep, "newline")) {
                    yield* this.pop({
                      type: "error",
                      offset: this.offset,
                      message: "Unexpected block-seq-ind on same line with key",
                      source: this.source
                    });
                    return;
                  }
                } else if (atMapIndent) {
                  map.items.push({ start });
                }
                this.stack.push(bv);
                return;
              }
            }
          }
        }
        yield* this.pop();
        yield* this.step();
      }
      *blockSequence(seq) {
        const it = seq.items[seq.items.length - 1];
        switch (this.type) {
          case "newline":
            if (it.value) {
              const end = "end" in it.value ? it.value.end : void 0;
              const last = Array.isArray(end) ? end[end.length - 1] : void 0;
              if (last?.type === "comment")
                end?.push(this.sourceToken);
              else
                seq.items.push({ start: [this.sourceToken] });
            } else
              it.start.push(this.sourceToken);
            return;
          case "space":
          case "comment":
            if (it.value)
              seq.items.push({ start: [this.sourceToken] });
            else {
              if (this.atIndentedComment(it.start, seq.indent)) {
                const prev = seq.items[seq.items.length - 2];
                const end = prev?.value?.end;
                if (Array.isArray(end)) {
                  arrayPushArray(end, it.start);
                  end.push(this.sourceToken);
                  seq.items.pop();
                  return;
                }
              }
              it.start.push(this.sourceToken);
            }
            return;
          case "anchor":
          case "tag":
            if (it.value || this.indent <= seq.indent)
              break;
            it.start.push(this.sourceToken);
            return;
          case "seq-item-ind":
            if (this.indent !== seq.indent)
              break;
            if (it.value || includesToken(it.start, "seq-item-ind"))
              seq.items.push({ start: [this.sourceToken] });
            else
              it.start.push(this.sourceToken);
            return;
        }
        if (this.indent > seq.indent) {
          const bv = this.startBlockValue(seq);
          if (bv) {
            this.stack.push(bv);
            return;
          }
        }
        yield* this.pop();
        yield* this.step();
      }
      *flowCollection(fc) {
        const it = fc.items[fc.items.length - 1];
        if (this.type === "flow-error-end") {
          let top;
          do {
            yield* this.pop();
            top = this.peek(1);
          } while (top?.type === "flow-collection");
        } else if (fc.end.length === 0) {
          switch (this.type) {
            case "comma":
            case "explicit-key-ind":
              if (!it || it.sep)
                fc.items.push({ start: [this.sourceToken] });
              else
                it.start.push(this.sourceToken);
              return;
            case "map-value-ind":
              if (!it || it.value)
                fc.items.push({ start: [], key: null, sep: [this.sourceToken] });
              else if (it.sep)
                it.sep.push(this.sourceToken);
              else
                Object.assign(it, { key: null, sep: [this.sourceToken] });
              return;
            case "space":
            case "comment":
            case "newline":
            case "anchor":
            case "tag":
              if (!it || it.value)
                fc.items.push({ start: [this.sourceToken] });
              else if (it.sep)
                it.sep.push(this.sourceToken);
              else
                it.start.push(this.sourceToken);
              return;
            case "alias":
            case "scalar":
            case "single-quoted-scalar":
            case "double-quoted-scalar": {
              const fs7 = this.flowScalar(this.type);
              if (!it || it.value)
                fc.items.push({ start: [], key: fs7, sep: [] });
              else if (it.sep)
                this.stack.push(fs7);
              else
                Object.assign(it, { key: fs7, sep: [] });
              return;
            }
            case "flow-map-end":
            case "flow-seq-end":
              fc.end.push(this.sourceToken);
              return;
          }
          const bv = this.startBlockValue(fc);
          if (bv)
            this.stack.push(bv);
          else {
            yield* this.pop();
            yield* this.step();
          }
        } else {
          const parent = this.peek(2);
          if (parent.type === "block-map" && (this.type === "map-value-ind" && parent.indent === fc.indent || this.type === "newline" && !parent.items[parent.items.length - 1].sep)) {
            yield* this.pop();
            yield* this.step();
          } else if (this.type === "map-value-ind" && parent.type !== "flow-collection") {
            const prev = getPrevProps(parent);
            const start = getFirstKeyStartProps(prev);
            fixFlowSeqItems(fc);
            const sep3 = fc.end.splice(1, fc.end.length);
            sep3.push(this.sourceToken);
            const map = {
              type: "block-map",
              offset: fc.offset,
              indent: fc.indent,
              items: [{ start, key: fc, sep: sep3 }]
            };
            this.onKeyLine = true;
            this.stack[this.stack.length - 1] = map;
          } else {
            yield* this.lineEnd(fc);
          }
        }
      }
      flowScalar(type) {
        if (this.onNewLine) {
          let nl = this.source.indexOf("\n") + 1;
          while (nl !== 0) {
            this.onNewLine(this.offset + nl);
            nl = this.source.indexOf("\n", nl) + 1;
          }
        }
        return {
          type,
          offset: this.offset,
          indent: this.indent,
          source: this.source
        };
      }
      startBlockValue(parent) {
        switch (this.type) {
          case "alias":
          case "scalar":
          case "single-quoted-scalar":
          case "double-quoted-scalar":
            return this.flowScalar(this.type);
          case "block-scalar-header":
            return {
              type: "block-scalar",
              offset: this.offset,
              indent: this.indent,
              props: [this.sourceToken],
              source: ""
            };
          case "flow-map-start":
          case "flow-seq-start":
            return {
              type: "flow-collection",
              offset: this.offset,
              indent: this.indent,
              start: this.sourceToken,
              items: [],
              end: []
            };
          case "seq-item-ind":
            return {
              type: "block-seq",
              offset: this.offset,
              indent: this.indent,
              items: [{ start: [this.sourceToken] }]
            };
          case "explicit-key-ind": {
            this.onKeyLine = true;
            const prev = getPrevProps(parent);
            const start = getFirstKeyStartProps(prev);
            start.push(this.sourceToken);
            return {
              type: "block-map",
              offset: this.offset,
              indent: this.indent,
              items: [{ start, explicitKey: true }]
            };
          }
          case "map-value-ind": {
            this.onKeyLine = true;
            const prev = getPrevProps(parent);
            const start = getFirstKeyStartProps(prev);
            return {
              type: "block-map",
              offset: this.offset,
              indent: this.indent,
              items: [{ start, key: null, sep: [this.sourceToken] }]
            };
          }
        }
        return null;
      }
      atIndentedComment(start, indent) {
        if (this.type !== "comment")
          return false;
        if (this.indent <= indent)
          return false;
        return start.every((st) => st.type === "newline" || st.type === "space");
      }
      *documentEnd(docEnd) {
        if (this.type !== "doc-mode") {
          if (docEnd.end)
            docEnd.end.push(this.sourceToken);
          else
            docEnd.end = [this.sourceToken];
          if (this.type === "newline")
            yield* this.pop();
        }
      }
      *lineEnd(token) {
        switch (this.type) {
          case "comma":
          case "doc-start":
          case "doc-end":
          case "flow-seq-end":
          case "flow-map-end":
          case "map-value-ind":
            yield* this.pop();
            yield* this.step();
            break;
          case "newline":
            this.onKeyLine = false;
          // fallthrough
          case "space":
          case "comment":
          default:
            if (token.end)
              token.end.push(this.sourceToken);
            else
              token.end = [this.sourceToken];
            if (this.type === "newline")
              yield* this.pop();
        }
      }
    };
    exports.Parser = Parser;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/public-api.js
var require_public_api = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/public-api.js"(exports) {
    "use strict";
    var composer = require_composer();
    var Document = require_Document();
    var errors = require_errors();
    var log = require_log();
    var identity = require_identity();
    var lineCounter = require_line_counter();
    var parser = require_parser();
    function parseOptions(options) {
      const prettyErrors = options.prettyErrors !== false;
      const lineCounter$1 = options.lineCounter || prettyErrors && new lineCounter.LineCounter() || null;
      return { lineCounter: lineCounter$1, prettyErrors };
    }
    function parseAllDocuments(source, options = {}) {
      const { lineCounter: lineCounter2, prettyErrors } = parseOptions(options);
      const parser$1 = new parser.Parser(lineCounter2?.addNewLine);
      const composer$1 = new composer.Composer(options);
      const docs = Array.from(composer$1.compose(parser$1.parse(source)));
      if (prettyErrors && lineCounter2)
        for (const doc of docs) {
          doc.errors.forEach(errors.prettifyError(source, lineCounter2));
          doc.warnings.forEach(errors.prettifyError(source, lineCounter2));
        }
      if (docs.length > 0)
        return docs;
      return Object.assign([], { empty: true }, composer$1.streamInfo());
    }
    function parseDocument2(source, options = {}) {
      const { lineCounter: lineCounter2, prettyErrors } = parseOptions(options);
      const parser$1 = new parser.Parser(lineCounter2?.addNewLine);
      const composer$1 = new composer.Composer(options);
      let doc = null;
      for (const _doc of composer$1.compose(parser$1.parse(source), true, source.length)) {
        if (!doc)
          doc = _doc;
        else if (doc.options.logLevel !== "silent") {
          doc.errors.push(new errors.YAMLParseError(_doc.range.slice(0, 2), "MULTIPLE_DOCS", "Source contains multiple documents; please use YAML.parseAllDocuments()"));
          break;
        }
      }
      if (prettyErrors && lineCounter2) {
        doc.errors.forEach(errors.prettifyError(source, lineCounter2));
        doc.warnings.forEach(errors.prettifyError(source, lineCounter2));
      }
      return doc;
    }
    function parse2(src, reviver, options) {
      let _reviver = void 0;
      if (typeof reviver === "function") {
        _reviver = reviver;
      } else if (options === void 0 && reviver && typeof reviver === "object") {
        options = reviver;
      }
      const doc = parseDocument2(src, options);
      if (!doc)
        return null;
      doc.warnings.forEach((warning) => log.warn(doc.options.logLevel, warning));
      if (doc.errors.length > 0) {
        if (doc.options.logLevel !== "silent")
          throw doc.errors[0];
        else
          doc.errors = [];
      }
      return doc.toJS(Object.assign({ reviver: _reviver }, options));
    }
    function stringify2(value, replacer, options) {
      let _replacer = null;
      if (typeof replacer === "function" || Array.isArray(replacer)) {
        _replacer = replacer;
      } else if (options === void 0 && replacer) {
        options = replacer;
      }
      if (typeof options === "string")
        options = options.length;
      if (typeof options === "number") {
        const indent = Math.round(options);
        options = indent < 1 ? void 0 : indent > 8 ? { indent: 8 } : { indent };
      }
      if (value === void 0) {
        const { keepUndefined } = options ?? replacer ?? {};
        if (!keepUndefined)
          return void 0;
      }
      if (identity.isDocument(value) && !_replacer)
        return value.toString(options);
      return new Document.Document(value, _replacer, options).toString(options);
    }
    exports.parse = parse2;
    exports.parseAllDocuments = parseAllDocuments;
    exports.parseDocument = parseDocument2;
    exports.stringify = stringify2;
  }
});

// ../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/index.js
var require_dist = __commonJS({
  "../../arsumbris/au-host/node_modules/.pnpm/yaml@2.9.0/node_modules/yaml/dist/index.js"(exports) {
    "use strict";
    var composer = require_composer();
    var Document = require_Document();
    var Schema = require_Schema();
    var errors = require_errors();
    var Alias = require_Alias();
    var identity = require_identity();
    var Pair = require_Pair();
    var Scalar2 = require_Scalar();
    var YAMLMap2 = require_YAMLMap();
    var YAMLSeq2 = require_YAMLSeq();
    var cst = require_cst();
    var lexer = require_lexer();
    var lineCounter = require_line_counter();
    var parser = require_parser();
    var publicApi = require_public_api();
    var visit = require_visit();
    exports.Composer = composer.Composer;
    exports.Document = Document.Document;
    exports.Schema = Schema.Schema;
    exports.YAMLError = errors.YAMLError;
    exports.YAMLParseError = errors.YAMLParseError;
    exports.YAMLWarning = errors.YAMLWarning;
    exports.Alias = Alias.Alias;
    exports.isAlias = identity.isAlias;
    exports.isCollection = identity.isCollection;
    exports.isDocument = identity.isDocument;
    exports.isMap = identity.isMap;
    exports.isNode = identity.isNode;
    exports.isPair = identity.isPair;
    exports.isScalar = identity.isScalar;
    exports.isSeq = identity.isSeq;
    exports.Pair = Pair.Pair;
    exports.Scalar = Scalar2.Scalar;
    exports.YAMLMap = YAMLMap2.YAMLMap;
    exports.YAMLSeq = YAMLSeq2.YAMLSeq;
    exports.CST = cst;
    exports.Lexer = lexer.Lexer;
    exports.LineCounter = lineCounter.LineCounter;
    exports.Parser = parser.Parser;
    exports.parse = publicApi.parse;
    exports.parseAllDocuments = publicApi.parseAllDocuments;
    exports.parseDocument = publicApi.parseDocument;
    exports.stringify = publicApi.stringify;
    exports.visit = visit.visit;
    exports.visitAsync = visit.visitAsync;
  }
});

// ../../arsumbris/au-host/app/src/main/daemon.ts
import * as fs3 from "node:fs";

// ../../arsumbris/au-engine-sdk/src/wire.ts
var WIRE_SCHEMA_VERSION = 29;
var WireError = class extends Error {
  name = "WireError";
  /**
   * The error frame's optional `detail`: machine-usable context the daemon
   * attaches to a rejection (e.g. `current_hash` on a `mutate: write_file`
   * staleness conflict, `occurrences` on a non-unique `edit_file`). Absent for
   * errors that carry none. Explicit field + assignment, not a parameter
   * property — node's strip-only type stripping rejects those.
   */
  detail;
  constructor(message2, detail) {
    super(message2);
    this.detail = detail;
  }
};
function schemaMismatchMessage(actual, expected = WIRE_SCHEMA_VERSION) {
  return `wire schema mismatch: the daemon speaks schema_version ${actual}, this consumer expects ${expected} \u2014 ` + (actual > expected ? "update the consumer (or its SDK) to the daemon\u2019s wire" : "update the daemon to the consumer\u2019s wire");
}
var WireSchemaMismatchError = class extends Error {
  name = "WireSchemaMismatchError";
  // Explicit fields + constructor assignment rather than parameter properties:
  // the SDK is consumed as TS source, and node's strip-only type stripping
  // (the documented plain-node path) rejects parameter properties.
  actual;
  expected;
  constructor(actual, expected = WIRE_SCHEMA_VERSION) {
    super(schemaMismatchMessage(actual, expected));
    this.actual = actual;
    this.expected = expected;
  }
};

// ../../arsumbris/au-engine-sdk/src/stamps.ts
function toWireStamps(stamps) {
  if (stamps === void 0 || stamps.length === 0) return {};
  return {
    stamps: stamps.map((stamp) => ({
      field: stamp.field,
      record: stamp.record,
      ...stamp.matchOn !== void 0 ? { match_on: stamp.matchOn } : {}
    }))
  };
}

// ../../arsumbris/au-engine-sdk/src/read-helpers.ts
async function issueRead(reader, request, unwrap = true) {
  let response;
  try {
    response = await reader.read(request);
  } catch (err) {
    if (err instanceof WireError) return { ok: false, error: err.message };
    throw err;
  }
  if ("ok" in response && !response.ok) return { ok: false, error: response.error };
  if (!response.ready) return { ready: false };
  const env = response.result;
  const payload = unwrap ? env?.[request.read] : env;
  return { ready: true, version: response.version, result: payload };
}
function readSubtypes(reader, base, scope) {
  return issueRead(reader, { read: "subtypes", base, ...scope !== void 0 && { scope } }, false);
}
function readPreviewMutation(reader, op) {
  const request = op.op === "write_file" ? { read: "preview_mutation", op: "write_file", path: op.path, content: op.content, ...toWireStamps(op.stamps) } : op.op === "edit_file" ? {
    read: "preview_mutation",
    op: "edit_file",
    path: op.path,
    old_string: op.oldString,
    new_string: op.newString,
    ...op.replaceAll !== void 0 && { replace_all: op.replaceAll },
    ...toWireStamps(op.stamps)
  } : { read: "preview_mutation", op: "delete_file", path: op.path };
  return issueRead(reader, request);
}
function readResolveTarget(reader, target, origin) {
  return issueRead(reader, { read: "resolve_target", target, ...origin !== void 0 && { origin } });
}
function readContent(reader, path13) {
  return issueRead(reader, { read: "content", path: path13 });
}
function readResolveMember(reader, path13) {
  return issueRead(reader, { read: "resolve_member", path: path13 });
}
function readDeviceConfig(reader) {
  return issueRead(reader, { read: "device_config" });
}

// ../../arsumbris/au-engine-sdk/src/ensure-mixins.ts
function toWireEnsureMixins(ensureMixins, strict) {
  if (ensureMixins === void 0 || ensureMixins.length === 0) return {};
  return {
    ensure_mixins: ensureMixins,
    ...strict !== void 0 ? { ensure_mixins_strict: strict } : {}
  };
}

// ../../arsumbris/au-engine-sdk/src/attribution.ts
function toWireAttribution(attribution) {
  if (attribution === void 0 || attribution.length === 0) return {};
  return { attribution: attribution.map((entry) => ({ key: entry.key, value: entry.value })) };
}

// ../../arsumbris/au-engine-sdk/src/wikilink.ts
var FRAGMENT_DELIMS = ["#", "^", ":"];
var IDENTIFIER = /^[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z][A-Za-z0-9_-]*)*$/;
function isValidIdentifier(s) {
  return IDENTIFIER.test(s);
}
function indexOfAny(s, chars, from = 0) {
  let best = -1;
  for (const c of chars) {
    const i = s.indexOf(c, from);
    if (i !== -1 && (best === -1 || i < best)) best = i;
  }
  return best;
}
function parseWikilink(s) {
  const t = s.trim();
  if (t.length < 4 || !t.startsWith("[[") || !t.endsWith("]]")) {
    return { ok: false, error: "not-a-wikilink" };
  }
  return parseWikilinkInner(t.slice(2, -2));
}
function parseWikilinkInner(rawInner) {
  const inner = rawInner.trim();
  if (inner.length === 0) return { ok: false, error: "empty-inner" };
  let namePart;
  let repo;
  let commit;
  let frag;
  const r = inner.indexOf("::");
  if (r !== -1) {
    if (indexOfAny(inner.slice(0, r), FRAGMENT_DELIMS) !== -1) {
      return { ok: false, error: "repo-out-of-order" };
    }
    const after = inner.slice(r + 2);
    if (after.indexOf("::") !== -1) {
      return { ok: false, error: "repo-out-of-order" };
    }
    let repoEnd = indexOfAny(after, ["#", "^", ":", "@"]);
    if (repoEnd === -1) repoEnd = after.length;
    const repoVal = after.slice(0, repoEnd).trim();
    let rest;
    if (after.charAt(repoEnd) === "@") {
      const afterAt = after.slice(repoEnd + 1);
      let commitEnd = indexOfAny(afterAt, FRAGMENT_DELIMS);
      if (commitEnd === -1) commitEnd = afterAt.length;
      const commitVal = afterAt.slice(0, commitEnd).trim();
      if (commitVal.length === 0) return { ok: false, error: "empty-commit" };
      commit = commitVal;
      rest = afterAt.slice(commitEnd);
    } else {
      commit = null;
      rest = after.slice(repoEnd);
    }
    if (repoVal.length === 0) {
      if (commit === null) return { ok: false, error: "empty-repo" };
      repo = null;
    } else if (!isValidIdentifier(repoVal)) {
      return { ok: false, error: "invalid-repo-name" };
    } else {
      repo = repoVal;
    }
    namePart = inner.slice(0, r);
    frag = rest;
  } else {
    let nameEnd = indexOfAny(inner, FRAGMENT_DELIMS);
    if (nameEnd === -1) nameEnd = inner.length;
    namePart = inner.slice(0, nameEnd);
    repo = null;
    commit = null;
    frag = inner.slice(nameEnd);
  }
  const hashIdx = frag.indexOf("#");
  const caretIdx = frag.indexOf("^");
  if (hashIdx !== -1 && caretIdx !== -1 && caretIdx < hashIdx) {
    return { ok: false, error: "reversed-delimiters" };
  }
  let fieldIdx;
  if (caretIdx !== -1) {
    const rel = frag.slice(caretIdx + 1).indexOf(":");
    fieldIdx = rel === -1 ? -1 : caretIdx + 1 + rel;
  } else if (hashIdx !== -1) {
    fieldIdx = -1;
  } else {
    fieldIdx = frag.indexOf(":");
  }
  const firstColon = frag.indexOf(":");
  if (firstColon !== -1) {
    const anchorEnd = caretIdx === -1 ? frag.length : caretIdx;
    const isHeadingText = hashIdx !== -1 && firstColon > hashIdx && firstColon < anchorEnd;
    if (!isHeadingText && firstColon !== fieldIdx) {
      return { ok: false, error: "field-out-of-order" };
    }
  }
  const target = namePart.trim();
  if (target.length === 0) {
    const locating = caretIdx !== -1 || hashIdx !== -1;
    const anyFragment = locating || fieldIdx !== -1;
    if (commit !== null) {
      if (anyFragment) return { ok: false, error: "empty-target" };
    } else if (repo !== null || !locating) {
      return { ok: false, error: "empty-target" };
    }
  }
  let anchor = null;
  if (hashIdx !== -1) {
    const anchorEnd = caretIdx === -1 ? frag.length : caretIdx;
    const a = frag.slice(hashIdx + 1, anchorEnd).trim();
    if (a.length === 0) return { ok: false, error: "empty-anchor" };
    anchor = a;
  }
  let blockId = null;
  if (caretIdx !== -1) {
    const referent = frag.charAt(caretIdx + 1) === "^";
    const idStart = caretIdx + (referent ? 2 : 1);
    const blockEnd = fieldIdx === -1 ? frag.length : fieldIdx;
    const b = frag.slice(idStart, blockEnd).trim();
    if (b.length === 0) return { ok: false, error: "empty-block-id" };
    blockId = { id: b, referent };
  }
  let field = null;
  if (fieldIdx !== -1) {
    const value = frag.slice(fieldIdx + 1).trim();
    if (value.length === 0) return { ok: false, error: "empty-field" };
    if (!isValidIdentifier(value)) return { ok: false, error: "invalid-field-name" };
    field = value;
  }
  return { ok: true, parts: { target, repo, commit, anchor, block_id: blockId, field } };
}
function parseTypeName(s) {
  const idx = s.indexOf("::");
  if (idx === -1) return { name: s };
  const repo = s.slice(idx + 2);
  return repo.length === 0 ? { name: s.slice(0, idx) } : { name: s.slice(0, idx), repo };
}

// ../../arsumbris/au-engine-sdk/src/content-hash.ts
var U64_MASK = 0xffffffffffffffffn;
var FNV_OFFSET_BASIS = 0xcbf29ce484222325n;
var FNV_PRIME = 0x100000001b3n;
function fnv1a64(bytes) {
  let hash = FNV_OFFSET_BASIS;
  for (const b of bytes) {
    hash ^= BigInt(b);
    hash = hash * FNV_PRIME & U64_MASK;
  }
  return hash;
}
function contentHash(bytes) {
  return fnv1a64(bytes).toString(16).padStart(16, "0");
}

// ../../arsumbris/au-engine-sdk/src/subscribe-helpers.ts
function toTypedSubscriber(raw) {
  return {
    subscribe(request, onEvent) {
      return raw.subscribe(request, {
        onInitialValue: (frame) => onEvent({ kind: "initial-value", atVersion: frame.at_version, result: frame.result }),
        onChangeEvent: (frame) => onEvent({
          kind: "change",
          changeKind: frame.kind,
          atVersion: frame.at_version,
          scopeHint: frame.scope_hint
        }),
        onClose: (error, reason) => onEvent({ kind: "closed", error, reason })
      });
    }
  };
}

// ../../arsumbris/au-engine-sdk/src/hardening.ts
function manageConnection(connect2, options) {
  const initialDelayMs = options?.initialDelayMs ?? 1e3;
  const maxDelayMs = options?.maxDelayMs ?? 15e3;
  let state = "disconnected";
  let client = null;
  let closed = false;
  let fatalError = null;
  let timer = null;
  let failures = 0;
  const listeners = /* @__PURE__ */ new Set();
  const waiters = [];
  const transition = (next, error) => {
    state = next;
    for (const listener of listeners) listener(next, error);
  };
  const scheduleRetry = () => {
    if (closed) return;
    const delay = Math.min(initialDelayMs * 2 ** failures, maxDelayMs);
    failures++;
    timer = setTimeout(() => {
      timer = null;
      void open2();
    }, delay);
  };
  const open2 = async () => {
    if (closed) return;
    transition("connecting");
    let next;
    try {
      next = await connect2();
    } catch (err) {
      transition("disconnected", err instanceof Error ? err : new Error(String(err)));
      scheduleRetry();
      return;
    }
    if (closed) {
      next.close();
      return;
    }
    failures = 0;
    client = next;
    next.onClose((err) => {
      if (client !== next) return;
      client = null;
      if (closed) return;
      if (err instanceof WireSchemaMismatchError) {
        fatalError = err;
        transition("disconnected", err);
        for (const waiter of waiters.splice(0)) waiter.reject(err);
        return;
      }
      transition("disconnected", err);
      scheduleRetry();
    });
    transition("connected");
    for (const waiter of waiters.splice(0)) waiter.resolve(next);
  };
  void open2();
  return {
    get state() {
      return state;
    },
    get client() {
      return client;
    },
    onStateChange(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    acquire() {
      if (fatalError) return Promise.reject(fatalError);
      if (closed) return Promise.reject(new Error("connection manager closed"));
      if (client) return Promise.resolve(client);
      return new Promise((resolve3, reject) => {
        waiters.push({ resolve: resolve3, reject });
      });
    },
    close() {
      if (closed) return;
      closed = true;
      if (timer) clearTimeout(timer);
      const live = client;
      client = null;
      live?.close();
      transition("disconnected");
      for (const waiter of waiters.splice(0)) waiter.reject(new Error("connection manager closed"));
    }
  };
}

// ../../arsumbris/au-engine-sdk/src/frame.ts
function encodeFrame(message2) {
  const body = Buffer.from(JSON.stringify(message2), "utf8");
  const prefix = Buffer.alloc(4);
  prefix.writeUInt32BE(body.length, 0);
  return Buffer.concat([prefix, body]);
}
var DEFAULT_MAX_FRAME_BYTES = 64 * 1024 * 1024;
var FrameTooLargeError = class extends Error {
  name = "FrameTooLargeError";
  // Explicit fields, not parameter properties: node's strip-only type stripping
  // (the documented plain-node path) rejects parameter properties.
  length;
  max;
  constructor(length, max) {
    super(`frame length ${length} exceeds maximum ${max}`);
    this.length = length;
    this.max = max;
  }
};
var FrameDecoder = class {
  // Chunks are buffered as received, never recopied on arrival. A single
  // growing `Buffer.concat` per push is O(n²) while a large frame accumulates
  // across many chunks; deferring the copy until a whole frame has landed
  // makes reassembly O(frame size) instead.
  chunks = [];
  buffered = 0;
  // Explicit field, not a parameter property: node's strip-only type stripping
  // (the documented plain-node path) rejects parameter properties.
  maxFrameBytes;
  constructor(maxFrameBytes = DEFAULT_MAX_FRAME_BYTES) {
    this.maxFrameBytes = maxFrameBytes;
  }
  push(chunk) {
    if (chunk.length > 0) {
      this.chunks.push(chunk);
      this.buffered += chunk.length;
    }
    const values = [];
    while (this.buffered >= 4) {
      const length = this.readPrefix();
      if (length > this.maxFrameBytes) throw new FrameTooLargeError(length, this.maxFrameBytes);
      if (this.buffered < 4 + length) break;
      const frame = this.take(4 + length);
      try {
        values.push(JSON.parse(frame.toString("utf8", 4)));
      } catch {
      }
    }
    return values;
  }
  /** The big-endian uint32 length prefix, reading across chunk boundaries. */
  readPrefix() {
    let value = 0;
    let read = 0;
    for (const chunk of this.chunks) {
      for (let i = 0; i < chunk.length && read < 4; i++, read++) {
        value = value * 256 + chunk[i];
      }
      if (read >= 4) break;
    }
    return value;
  }
  /** Consume exactly `n` bytes from the front, returning them as one Buffer. */
  take(n) {
    this.buffered -= n;
    const head = this.chunks[0];
    if (head.length >= n) {
      if (head.length === n) this.chunks.shift();
      else this.chunks[0] = head.subarray(n);
      return head.subarray(0, n);
    }
    const out = Buffer.allocUnsafe(n);
    let offset = 0;
    while (offset < n) {
      const chunk = this.chunks[0];
      const want = n - offset;
      if (chunk.length <= want) {
        chunk.copy(out, offset);
        offset += chunk.length;
        this.chunks.shift();
      } else {
        chunk.copy(out, offset, 0, want);
        this.chunks[0] = chunk.subarray(want);
        offset += want;
      }
    }
    return out;
  }
};

// ../../arsumbris/au-engine-sdk/src/client.ts
import * as fs from "node:fs";
import * as net from "node:net";
import * as os from "node:os";
import * as path from "node:path";
function socketFileName(entry) {
  return `${contentHash(Buffer.from(entry, "utf8"))}.sock`;
}
function assertSegment(kind, value) {
  if (value.length === 0) throw new Error(`au path builder: ${kind} must be non-empty`);
  if (value.includes("/") || value.includes("\\") || value === "." || value === "..") {
    throw new Error(
      `au path builder: ${kind} "${value}" must be a single path segment (no separators, not "." or "..")`
    );
  }
}
function ownerCategoryDir(base, owner, category) {
  assertSegment("owner", owner);
  assertSegment("category", category);
  return path.join(base, ".arsumbris", owner, category);
}
function deviceBase(home) {
  return home ?? process.env.HOME ?? os.tmpdir();
}
function auDeviceDir(owner, category, home) {
  return ownerCategoryDir(deviceBase(home), owner, category);
}
function engineSocketDir(home) {
  return auDeviceDir("au-engine", "run", home);
}
function socketPath(entry) {
  const canonical = fs.realpathSync(entry);
  return path.join(engineSocketDir(), socketFileName(canonical));
}
function pidPath(entry) {
  const canonical = fs.realpathSync(entry);
  return path.join(engineSocketDir(), `${contentHash(Buffer.from(canonical, "utf8"))}.pid`);
}
function readDaemonPid(entry) {
  let raw;
  try {
    raw = fs.readFileSync(pidPath(entry), "utf8");
  } catch {
    return null;
  }
  const pid = Number.parseInt(raw.trim(), 10);
  return Number.isInteger(pid) && pid > 0 ? pid : null;
}
function pidAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (err) {
    return err.code === "EPERM";
  }
}
var DaemonClient = class _DaemonClient {
  socket;
  decoder = new FrameDecoder();
  nextId = 1;
  // Reads and subscribes share one id space; the daemon echoes the id on the
  // reply, so each map is keyed by the request's correlation id.
  pendingReads = /* @__PURE__ */ new Map();
  pendingResolves = /* @__PURE__ */ new Map();
  pendingMutates = /* @__PURE__ */ new Map();
  pendingRegisters = /* @__PURE__ */ new Map();
  pendingSubscribes = /* @__PURE__ */ new Map();
  // Keyed by the ack-assigned subscription_id, for the post-ack frames.
  subscriptions = /* @__PURE__ */ new Map();
  frameListeners = /* @__PURE__ */ new Set();
  closeListeners = /* @__PURE__ */ new Set();
  closed = false;
  closeNotified = false;
  // True once close() ran: the end was deliberate, so onClose reports no error.
  userClosed = false;
  constructor(socket) {
    this.socket = socket;
    socket.on("data", (chunk) => this.onData(chunk));
    socket.on("error", (err) => this.failAll(err));
    socket.on("close", () => this.failAll(this.userClosed ? void 0 : new Error("daemon connection closed")));
  }
  /**
   * Connect to the daemon serving `entry` — the path the engine was pointed at,
   * a folder-repo DIRECTORY (a directory carrying `.arsumbris/repo.yaml`). Derives
   * the hashed out-of-tree socket path from it (see `socketPath`). Rejects when
   * no daemon is reachable there.
   */
  static connect(entry) {
    return new Promise((resolve3, reject) => {
      const socket = net.createConnection(socketPath(entry));
      socket.once("connect", () => resolve3(new _DaemonClient(socket)));
      socket.once("error", (err) => reject(err));
    });
  }
  /** Issue a read, resolve its response frame. Rejects with `WireError` on an error frame, a plain Error on transport failure. */
  read(request) {
    if (this.closed) return Promise.reject(new Error("client closed"));
    return new Promise((resolve3, reject) => {
      const id = this.nextId++;
      try {
        this.send({ ...request, id });
      } catch (err) {
        reject(err instanceof Error ? err : new Error(String(err)));
        return;
      }
      this.pendingReads.set(id, { resolve: resolve3, reject });
    });
  }
  /**
   * Issue a `resolve` — resolve the served workspace's declared dependency
   * closure into the device-global package cache, write + commit a per-repo
   * package lock under each editable repo's `.arsumbris/`, and rebuild. The
   * package-manager verb; variant-less (empty args). Resolves a typed outcome
   * mirroring a read (see `TypedResolve`): `{ ok: false }` for a daemon error
   * frame (a manifest-less
   * tree-mode workspace), `{ ready: false }` while the ref is Deriving,
   * `{ ready: true; result }` with the `resolved` frame (the resolved members
   * plus any `failed` / `conflicts` and the per-repo lock `commits` /
   * `commit_errors` maps). Rejects only on transport failure.
   */
  resolve() {
    if (this.closed) return Promise.reject(new Error("client closed"));
    return new Promise((resolve3, reject) => {
      const id = this.nextId++;
      try {
        this.send({ resolve: {}, id });
      } catch (err) {
        reject(err instanceof Error ? err : new Error(String(err)));
        return;
      }
      this.pendingResolves.set(id, {
        // A `resolved` frame is success; a not-ready `response` frame means the
        // ref is still Deriving (same envelope a read gets).
        resolve: (frame) => resolve3(frame.type === "resolved" ? { ready: true, result: frame } : { ready: false }),
        // A wire error frame is an in-band outcome (the connection survives);
        // any other rejection is a transport failure and propagates.
        reject: (err) => err instanceof WireError ? resolve3({ ok: false, error: err.message }) : reject(err)
      });
    });
  }
  /**
   * Issue a `mutate: register` — write or update repo `name`'s `{ name, remote,
   * path }` entry in the per-user registry (`~/.arsumbris/au-engine/config/repos.yaml`),
   * then rebuild so a newly-locatable member mounts. `path` is the repo's local
   * absolute path on this machine; `remote` is its optional git remote.
   *
   * The consumer-driven bootstrap for a `peer-unmounted` dependency: a folder
   * picker supplies `path`, `register` records it. A CONFIG-sort mutation over a
   * DEVICE-GLOBAL file (outside every repo), so — unlike `setIgnores` — there is
   * NO git commit; it answers a distinct `registered` frame rather than the
   * standard mutate envelope, and has no Deriving arm.
   *
   * A bare `{ name, path }` re-register (no `remote`) PRESERVES the entry's
   * recorded remote rather than clearing it. Resolves a `TypedRegister`:
   * `{ ok: true; result }` with the `registered` frame (echoed `name` / `path`,
   * post-rebuild `version`), or `{ ok: false }` on a reject the connection
   * survives — an invalid repo name, a newline in `path` / `remote`, a
   * `dependency-identity-conflict` (an existing entry with a different `remote`,
   * or a `path` whose `repo.yaml` declares another name), an unreadable / absent
   * `repo.yaml` at `path` (register-before-clone is unsupported), or no
   * resolvable per-user config dir. Rejects only on transport failure.
   */
  register(name, path13, remote) {
    if (this.closed) return Promise.reject(new Error("client closed"));
    return new Promise((resolve3, reject) => {
      const id = this.nextId++;
      try {
        this.send({ mutate: "register", name, path: path13, ...remote !== void 0 && { remote }, id });
      } catch (err) {
        reject(err instanceof Error ? err : new Error(String(err)));
        return;
      }
      this.pendingRegisters.set(id, {
        // The one success reply is the `registered` frame.
        resolve: (frame) => resolve3({ ok: true, result: frame }),
        // A wire error frame is an in-band reject (the connection survives); any
        // other rejection is a transport failure and propagates.
        reject: (err) => err instanceof WireError ? resolve3({ ok: false, error: err.message }) : reject(err)
      });
    });
  }
  /**
   * Issue a `mutate: write_file` — full-content write, parent directories
   * created. `expectedHash` is the read-before-write guard (see
   * `WriteFileOptions`). Resolves a typed outcome (see `TypedMutate`); rejects
   * only on transport failure.
   */
  writeFile(path13, content, options = {}) {
    return this.issueMutate({
      mutate: "write_file",
      path: path13,
      content,
      ...options.expectedHash !== void 0 ? { expected_hash: options.expectedHash } : {},
      ...toWireStamps(options.stamps),
      ...toWireEnsureMixins(options.ensureMixins, options.ensureMixinsStrict),
      ...toWireAttribution(options.attribution)
    });
  }
  /**
   * Issue a `mutate: edit_file` — exact string replacement. `oldString` must
   * match exactly; by default it must be unique (its own read-before-write
   * precondition), `replaceAll` lifts that (see `EditFileOptions`). Resolves a
   * typed outcome (see `TypedMutate`); rejects only on transport failure.
   */
  editFile(path13, oldString, newString, options = {}) {
    return this.issueMutate({
      mutate: "edit_file",
      path: path13,
      old_string: oldString,
      new_string: newString,
      ...options.replaceAll !== void 0 ? { replace_all: options.replaceAll } : {},
      ...toWireStamps(options.stamps),
      ...toWireEnsureMixins(options.ensureMixins, options.ensureMixinsStrict),
      ...toWireAttribution(options.attribution)
    });
  }
  /**
   * Issue a `mutate: assign_block_id` — assign an engine-generated `^:` id to
   * the addressable entity enclosing byte offset `at` (e.g. from a span the
   * wire served). Idempotent: an already-addressed entity returns its existing
   * id unwritten. The success `result` adds `id` and `ref` (the `[[target^id]]`
   * reference). `stamps` is the optional write rider (see `Stamp`), all folded
   * into this write's commit onto `path`. Resolves a typed outcome (see
   * `TypedMutate`); rejects only on transport failure.
   */
  assignBlockId(path13, at, stamps) {
    return this.issueMutate({ mutate: "assign_block_id", path: path13, at, ...toWireStamps(stamps) });
  }
  /**
   * Issue a `mutate: edit_record` — patch a nested typed record's fields in
   * place, keyed by the `instances_of` `fieldPath` locator (an array of field
   * names and list indices, e.g. `["phases", 0, "actions", 1]`; the empty array
   * addresses the file-level instance). A byte-splice: only the touched field
   * bytes change, every other byte and every comment stays identical. `patch` is
   * a shallow field-to-value map (`type` re-types the record, replacing the
   * claim); v1 replaces a scalar field or inserts an absent one — a list/mapping
   * field replace, a `^` block-id key, and an empty `patch` reject. See
   * `RecordMutateOptions` for `expectedHash` (read-before-write guard) and
   * `onInvalid`. The success `result` is the standard envelope (no new fields).
   * Resolves a typed outcome (see `TypedMutate`); rejects only on transport
   * failure.
   */
  editRecord(path13, fieldPath, patch, options = {}) {
    return this.issueMutate({
      mutate: "edit_record",
      path: path13,
      field_path: fieldPath,
      patch,
      ...options.expectedHash !== void 0 ? { expected_hash: options.expectedHash } : {},
      ...options.onInvalid !== void 0 ? { on_invalid: options.onInvalid } : {},
      ...toWireStamps(options.stamps)
    });
  }
  /**
   * Issue a `mutate: append_record` — append one element to the sequence the
   * `fieldPath` locator addresses, a byte-splice after the last element so every
   * existing element and its comments stay identical. An empty `[]` sequence is
   * seeded (rewritten to a block list); a bare `key:` (null, no `[]`) is not a
   * seed target and rejects. `value` is the element (a record or a scalar),
   * rendered to YAML by the engine. See `RecordMutateOptions` for `expectedHash`
   * and `onInvalid`. The success `result` is the standard envelope (no new
   * fields). Resolves a typed outcome (see `TypedMutate`); rejects only on
   * transport failure.
   */
  appendRecord(path13, fieldPath, value, options = {}) {
    return this.issueMutate({
      mutate: "append_record",
      path: path13,
      field_path: fieldPath,
      value,
      ...options.expectedHash !== void 0 ? { expected_hash: options.expectedHash } : {},
      ...options.onInvalid !== void 0 ? { on_invalid: options.onInvalid } : {},
      ...toWireStamps(options.stamps)
    });
  }
  /**
   * Issue a `mutate: delete_file` — remove the file; the rebuild drops its node
   * from the graph. `options.expectedHash` is the read-before-write guard (a
   * mismatch rejects without deleting, with `detail.current_hash`); deleting an
   * absent file rejects, no silent success. The success `result` carries
   * `hash: null` (the target is gone) and `reflected: true` (no content to lag),
   * plus `last_live_commit`, the parent of the deletion commit (the last commit
   * where the file existed) on-git, for a tombstone pin. `options.attribution`
   * (schema 26) folds `{ key, value }` trailers into the deletion commit.
   * Resolves a typed outcome (see `TypedMutate`); rejects only on transport
   * failure.
   */
  deleteFile(path13, options = {}) {
    return this.issueMutate({
      mutate: "delete_file",
      path: path13,
      ...options.expectedHash !== void 0 ? { expected_hash: options.expectedHash } : {},
      ...toWireAttribution(options.attribution)
    });
  }
  /**
   * Issue a `mutate: promote` — extract the inline `^:` record located by
   * `locator` (`{ at }` for a record with no id, `{ blockId }` for one that has
   * it) out of host `path` into its own file at `to`, leaving a `[[to]]`
   * reference where the record sat and rewriting every inbound `[[path^id]]`
   * referrer to `[[to]]`. The record's whole nested `^:` block-id subtree
   * travels to the new file; a referrer to a nested id keeps its id under `to`
   * (`[[path^nested]]` → `[[to^nested]]`). The extraction, the host edit, and
   * every referrer rewrite commit as one saga, one `Mutation-Id` across every
   * repo touched; each rewritten referrer is guarded by a read-before-write
   * hash check, so one that drifted on disk rejects the whole refactor.
   * The success `result` carries the standard envelope (`hash` is the new
   * file's content hash). `stamps` is the optional write rider (see `Stamp`),
   * all folded into this write's commit onto the new file `to`. Resolves a typed
   * outcome (see `TypedMutate`); rejects only on transport failure.
   */
  promote(path13, to, locator, stamps) {
    return this.issueMutate({
      mutate: "promote",
      path: path13,
      to,
      ..."at" in locator ? { at: locator.at } : { block_id: locator.blockId },
      ...toWireStamps(stamps)
    });
  }
  /**
   * Issue a `mutate: inline` — the dual of `promote`. Fold file `path` into host
   * `into` as an inline `^:id` record holding `path`'s frontmatter: the chosen
   * `[[path]]` reference in `into` becomes the record, every other whole-file
   * `[[path]]` in `into` becomes the local `[[^id]]`, every cross-file
   * `[[path]]` becomes `[[into^id]]`, and `path` is deleted — all as one saga,
   * one `Mutation-Id`. `at` (a byte offset in `into` landing on the `[[path]]`
   * reference to host) is required only when `into` references `path` more than
   * once. A nested `^:` id in `path`'s subtree that collides with one `into`
   * already declares is renamed during the fold, with every reference following.
   * Cross-file referrer rewrites are read-before-write hash-guarded. The success
   * `result` carries the standard envelope (`hash` is the host's new content
   * hash). `stamps` is the optional write rider (see `Stamp`), all folded into
   * this write's commit onto the host `into`. Resolves a typed outcome (see
   * `TypedMutate`); rejects only on transport failure.
   */
  inline(path13, into, at, stamps) {
    return this.issueMutate({
      mutate: "inline",
      path: path13,
      into,
      ...at !== void 0 ? { at } : {},
      ...toWireStamps(stamps)
    });
  }
  /**
   * Issue a `mutate: rename_block_id` — rename inline `^:` record `blockId` in
   * host `path` to `toBlockId`: the `^:` declaration changes, and every referrer
   * filtered to that id follows (`[[path^blockId]]` → `[[path^toBlockId]]`, a
   * host-local `[[^blockId]]` → `[[^toBlockId]]`), target/anchor/`:field`/`::repo`
   * preserved. The declaration edit and every referrer rewrite commit as one
   * saga, one `Mutation-Id`, each rewritten referrer read-before-write
   * hash-guarded. Scope is inline `^:` records only — a body-marker `^id`
   * rejects. The success `result` carries the standard envelope (`hash` is the
   * host's new content hash). `stamps` is the optional write rider (see `Stamp`),
   * all folded into this write's commit onto the host `path`. Resolves a typed
   * outcome (see `TypedMutate`); rejects only on transport failure.
   */
  renameBlockId(path13, blockId, toBlockId, stamps) {
    return this.issueMutate({
      mutate: "rename_block_id",
      path: path13,
      block_id: blockId,
      to_block_id: toBlockId,
      ...toWireStamps(stamps)
    });
  }
  /**
   * Issue a `mutate: rename` — move the file from `path` to `to` and rewrite
   * every inbound reference to point at the new name, all as one saga (one
   * `Mutation-Id` shared across every repo a referrer lives in). Each rewrite
   * preserves the referrer's spelling mode (`[[old]]` / `[[notes/old]]` /
   * `[[old.md]]` stay bare / path / extension), every fragment
   * (`#anchor` / `^block` / `:field`), and the `::repo` qualifier; only the name
   * changes. Same-repo only (a cross-repo `to` rejects), and a type-def file
   * rejects — moving one is `renameType`'s job, since its name derives from the
   * filename. The success `result` carries the standard envelope (`hash` is the
   * moved content's hash at `to`). `options` carries the two write riders (see
   * `RenameOptions`): `stamps` and the schema-25 `ensureMixins`, both folded into
   * this write's commit onto the destination `to`. Resolves a typed outcome (see
   * `TypedMutate`); rejects only on transport failure.
   */
  rename(path13, to, options = {}) {
    return this.issueMutate({
      mutate: "rename",
      path: path13,
      to,
      ...toWireStamps(options.stamps),
      ...toWireEnsureMixins(options.ensureMixins, options.ensureMixinsStrict)
    });
  }
  /**
   * Issue a `mutate: rename_type` — rename a type-def from `oldName` to
   * `newName`. The name derives from the filename, so the def file moves
   * (suffix and directory kept) and every reference follows, all as one saga
   * (one `Mutation-Id`). Two reference surfaces are rewritten together: the
   * type-name references in the owning repo (`type:` claims, `sealed:` branches,
   * slot shapes, colon-prefix keys, body `use:`, meta `- type:`, nested record
   * `type:` claims — none a wikilink, repo-local) and the wikilinks to the def
   * file across the mounted set (`[[name]]` def-ref / navigational links and
   * `file*`/path references, each re-pointed in its spelling mode). The def-file
   * move also writes a `Moved: <old> -> <new>` commit trailer, so a
   * commit-pinned `type<T>*@` reference traces forward. The type-vocabulary
   * sibling of `rename` (which refuses a type-def file). The success `result`
   * carries the standard envelope. Resolves a typed outcome (see `TypedMutate`);
   * rejects only on transport failure.
   *
   * `oldName` is bare (`foo`) or `::repo`-qualified (`foo::repo`): a `::repo`
   * selects which owner's identity to rename when two mounted repos own the
   * name, a bare name picks the first owner across the mounted set. `newName` is
   * always the owner's own new name, so it stays bare. Forwarded verbatim.
   */
  renameType(oldName, newName) {
    return this.issueMutate({ mutate: "rename_type", old_name: oldName, new_name: newName });
  }
  /**
   * Issue a `mutate: set_ignores` — replace member `root`'s `.auignore` scope
   * rules with `patterns` (the FULL replacement list; an empty list removes the
   * file, reverting to the default excludes), then re-scope. `root` names a
   * declared member root exactly, as the `ignores` read surfaces it.
   *
   * A CONFIG-sort mutation, a distinct sort from the graph mutations: it edits
   * which content enters the graph, not graph content. Its integrity contract is
   * deliberately relaxed — it MAY orphan references (newly excluding a referenced
   * file is a valid scope choice), which surface as advisory
   * `reference-target-missing` / `navigational-target-not-found` diagnostics on
   * the result, never a rejection. The one sanctioned write under `.arsumbris/`,
   * and only to `<root>/.arsumbris/.auignore` (a raw `write_file` there still
   * rejects).
   *
   * The success `result` is the standard envelope, but `.auignore` is out-of-band
   * config (never a catalog entry), so `hash` is null and `reflected` is the
   * delete-style "nothing to lag"; the re-scope runs before the response, so
   * `version` already reflects the new scope. Rejects (as `{ ok: false }`, nothing
   * written) a `root` that is not a declared member root, or a malformed pattern.
   * Resolves a typed outcome (see `TypedMutate`); rejects only on transport failure.
   */
  setIgnores(root, patterns) {
    return this.issueMutate({ mutate: "set_ignores", root, patterns });
  }
  /**
   * Issue a `mutate: set_config` — the write dual of the `config` read (see
   * `readConfig`), governing ONE consumer config file under
   * `<scope>/<consumer>/config/<file>`. `args` is the same `(scope, consumer,
   * file, type, root?)` addressing the read takes (`type` is the DECLARED floor);
   * `body` is EXACTLY ONE of `{ content }` (whole file) or `{ edit }` (keyed-record
   * byte-splice), see `SetConfigBody`. The write INJECTS `type: <declared>` when the
   * content declares no own top-level `type:`, so a governed write self-describes.
   *
   * A CONFIG-sort mutation, a second sanctioned bypass of the `.arsumbris/`
   * write-guard (like `setIgnores`): a raw `writeFile` under `.arsumbris/` still
   * rejects. Integrity is relaxed — a field-shape verdict is ADVISORY, never a
   * refusal (an unresolved `type` stores with `config-type-unresolved`, an absent
   * `type:` key with `config-type-unwritten`).
   *
   * The success `result` is the standard mutate envelope, but the file rides the
   * `.arsumbris` floor (out-of-band, no catalog entry, no re-scope, no rebuild), so
   * `hash` is the WRITTEN file's content hash (for the next `expectedHash`
   * compare-and-set), NOT a catalog hash, and `reflected` is the delete-style
   * "nothing to lag". REPO scope commits per mutation (`commit` / `commits` set);
   * MACHINE scope is device-global with no git commit (`commit` null, `commits`
   * `{}`), serialized by a cross-daemon file lock and written atomically.
   *
   * Rejects (as `{ ok: false }`, nothing written) a path-unsafe / reserved
   * `consumer` / `file`, an unknown repo-scope `root`, an `edit` of an absent file,
   * or an `expectedHash` mismatch. Resolves a typed outcome (see `TypedMutate`);
   * rejects only on transport failure. Additive — no `schema_version` bump.
   */
  setConfig(args, body, options = {}) {
    const write2 = "content" in body ? { content: body.content } : { edit: { field_path: body.edit.fieldPath, patch: body.edit.patch } };
    return this.issueMutate({
      mutate: "set_config",
      scope: args.scope,
      consumer: args.consumer,
      file: args.file,
      type: args.type,
      ...args.root !== void 0 ? { root: args.root } : {},
      ...write2,
      ...options.expectedHash !== void 0 ? { expected_hash: options.expectedHash } : {}
    });
  }
  /**
   * Send a mutation frame and settle its typed outcome. Both success and
   * not-ready arrive as an id-stamped `response`; a reject is an id-stamped
   * `error` frame (the connection survives), surfaced as `{ ok: false }` with
   * the reject's `detail`. Shared by every primitive helper.
   */
  issueMutate(mutation) {
    if (this.closed) return Promise.reject(new Error("client closed"));
    return new Promise((resolve3, reject) => {
      const id = this.nextId++;
      try {
        this.send({ ...mutation, id });
      } catch (err) {
        reject(err instanceof Error ? err : new Error(String(err)));
        return;
      }
      this.pendingMutates.set(id, {
        // A ready `response` carries the post-mutation `version` and the result
        // object; a not-ready one means the engine is still Deriving.
        resolve: (frame) => resolve3(
          frame.ready ? { ready: true, version: frame.version, result: frame.result } : { ready: false }
        ),
        // A wire error frame is an in-band reject (the connection survives),
        // carrying the reject's machine-usable `detail`; any other rejection is
        // a transport failure and propagates.
        reject: (err) => err instanceof WireError ? resolve3({ ok: false, error: err.message, detail: err.detail }) : reject(err)
      });
    });
  }
  /**
   * Open a subscription. Returns a detach function.
   *
   * The wire has no unsubscribe verb — a subscription lives until the
   * connection closes. Detaching stops local delivery only.
   */
  subscribe(request, handlers) {
    if (this.closed) {
      queueMicrotask(() => handlers.onClose?.("client closed", "transient"));
      return () => {
      };
    }
    const id = this.nextId++;
    try {
      this.send({ ...request, id });
    } catch (err) {
      const message2 = err instanceof Error ? err.message : String(err);
      queueMicrotask(() => handlers.onClose?.(message2, "transient"));
      return () => {
      };
    }
    const entry = { requestId: id, handlers, subscriptionId: null, detached: false };
    this.pendingSubscribes.set(id, entry);
    return () => {
      entry.detached = true;
      this.pendingSubscribes.delete(entry.requestId);
      if (entry.subscriptionId !== null) this.subscriptions.delete(entry.subscriptionId);
    };
  }
  send(request) {
    this.socket.write(encodeFrame(request));
  }
  /** True once the connection has failed or been closed. A closed client never recovers; reconnect. */
  get isClosed() {
    return this.closed;
  }
  /** Listen to non-response frames (ack, initial_value, change_event). */
  onFrame(listener) {
    this.frameListeners.add(listener);
    return () => this.frameListeners.delete(listener);
  }
  /**
   * Notified once when the connection ends, however it ends. The argument
   * tells the two apart: an `Error` for an unbidden end (daemon death,
   * transport failure, an oversized frame), `undefined` for a deliberate
   * local `close()` — a consumer that closed it knows why and need not treat
   * it as a fault.
   */
  onClose(listener) {
    this.closeListeners.add(listener);
    return () => this.closeListeners.delete(listener);
  }
  close() {
    this.userClosed = true;
    this.closed = true;
    this.socket.destroy();
  }
  onData(chunk) {
    let values;
    try {
      values = this.decoder.push(chunk);
    } catch (err) {
      const error = err instanceof Error ? err : new Error(String(err));
      this.failAll(error);
      this.close();
      return;
    }
    for (const value of values) {
      this.dispatchFrame(value);
    }
  }
  dispatchFrame(frame) {
    if (frame === null || typeof frame !== "object") {
      for (const listener of this.frameListeners) listener(frame);
      return;
    }
    if (typeof frame.schema_version === "number" && frame.schema_version !== WIRE_SCHEMA_VERSION) {
      const error = new WireSchemaMismatchError(frame.schema_version);
      this.failAll(error);
      this.close();
      return;
    }
    if (frame.type === "response") {
      const read = this.take(this.pendingReads, frame.id);
      if (read) read.resolve(frame);
      else {
        const res = this.take(this.pendingResolves, frame.id);
        if (res) res.resolve(frame);
        else this.take(this.pendingMutates, frame.id)?.resolve(frame);
      }
    } else if (frame.type === "resolved") {
      this.take(this.pendingResolves, frame.id)?.resolve(frame);
    } else if (frame.type === "registered") {
      this.take(this.pendingRegisters, frame.id)?.resolve(frame);
    } else if (frame.type === "error") {
      this.routeError(frame);
    } else if (frame.type === "ack") {
      this.onAck(frame);
    } else if (frame.type === "initial_value") {
      const entry = this.subscriptions.get(frame.subscription_id);
      entry?.handlers.onInitialValue?.(frame);
    } else if (frame.type === "change_event") {
      const entry = this.subscriptions.get(frame.subscription_id);
      entry?.handlers.onChangeEvent?.(frame);
    } else {
      for (const listener of this.frameListeners) listener(frame);
    }
  }
  /**
   * Take the pending entry a reply settles. By correlation id when present,
   * which is the normal path (the SDK always sends one). An id-less reply is
   * pathological; replies stay in request order, so fall back to the oldest.
   * An id that matches nothing returns nothing — never settle a stray.
   */
  take(map, id) {
    if (id !== void 0) {
      const entry2 = map.get(id);
      if (entry2) map.delete(id);
      return entry2;
    }
    const first = map.keys().next();
    if (first.done) return void 0;
    const entry = map.get(first.value);
    map.delete(first.value);
    return entry;
  }
  /**
   * Route an error frame to the request it answers. By id first; for an
   * id-less one, by `for` (the wire's self-routing discriminator). A subscribe
   * refusal is permanent (`rejected: true`); a read error is a `WireError` the
   * connection survives. Unattributable errors surface to raw listeners.
   */
  routeError(frame) {
    if (frame.id !== void 0) {
      const read = this.pendingReads.get(frame.id);
      if (read) {
        this.pendingReads.delete(frame.id);
        read.reject(new WireError(frame.error, frame.detail));
        return;
      }
      const sub = this.pendingSubscribes.get(frame.id);
      if (sub) {
        this.pendingSubscribes.delete(frame.id);
        sub.handlers.onClose?.(frame.error, "rejected");
        return;
      }
      const res = this.pendingResolves.get(frame.id);
      if (res) {
        this.pendingResolves.delete(frame.id);
        res.reject(new WireError(frame.error, frame.detail));
        return;
      }
      const reg = this.pendingRegisters.get(frame.id);
      if (reg) {
        this.pendingRegisters.delete(frame.id);
        reg.reject(new WireError(frame.error, frame.detail));
        return;
      }
      const mut = this.pendingMutates.get(frame.id);
      if (mut) {
        this.pendingMutates.delete(frame.id);
        mut.reject(new WireError(frame.error, frame.detail));
        return;
      }
    } else if (frame.for === "read") {
      const read = this.take(this.pendingReads, void 0);
      if (read) {
        read.reject(new WireError(frame.error, frame.detail));
        return;
      }
    } else if (frame.for === "subscribe") {
      const sub = this.take(this.pendingSubscribes, void 0);
      if (sub) {
        sub.handlers.onClose?.(frame.error, "rejected");
        return;
      }
    } else if (frame.for === "resolve") {
      const res = this.take(this.pendingResolves, void 0);
      if (res) {
        res.reject(new WireError(frame.error, frame.detail));
        return;
      }
    } else if (frame.for === "mutate") {
      const mut = this.take(this.pendingMutates, void 0);
      if (mut) {
        mut.reject(new WireError(frame.error, frame.detail));
        return;
      }
    }
    for (const listener of this.frameListeners) listener(frame);
  }
  onAck(frame) {
    const entry = this.take(this.pendingSubscribes, frame.id);
    if (!entry) return;
    entry.handlers.onAck?.(frame);
    entry.subscriptionId = frame.subscription_id;
    if (!entry.detached) this.subscriptions.set(frame.subscription_id, entry);
  }
  failAll(err) {
    if (!this.closeNotified) {
      this.closeNotified = true;
      for (const listener of this.closeListeners) listener(err);
    }
    if (this.closed && this.pendingReads.size === 0 && this.pendingResolves.size === 0 && this.pendingMutates.size === 0 && this.pendingRegisters.size === 0 && this.subscriptions.size === 0 && this.pendingSubscribes.size === 0) {
      return;
    }
    this.closed = true;
    const cause = err ?? new Error("client closed");
    const reason = cause instanceof WireSchemaMismatchError ? "fatal" : "transient";
    for (const p of this.pendingReads.values()) p.reject(cause);
    this.pendingReads.clear();
    for (const p of this.pendingResolves.values()) p.reject(cause);
    this.pendingResolves.clear();
    for (const p of this.pendingMutates.values()) p.reject(cause);
    this.pendingMutates.clear();
    for (const p of this.pendingRegisters.values()) p.reject(cause);
    this.pendingRegisters.clear();
    for (const entry of this.pendingSubscribes.values()) entry.handlers.onClose?.(cause.message, reason);
    this.pendingSubscribes.clear();
    for (const entry of this.subscriptions.values()) entry.handlers.onClose?.(cause.message, reason);
    this.subscriptions.clear();
  }
};
async function probeReady(entry) {
  let client;
  try {
    client = await DaemonClient.connect(entry);
  } catch {
    return null;
  }
  try {
    const response = await client.read({ read: "lifecycle" });
    const result = response.result?.lifecycle ?? {};
    return {
      ready: response.ready,
      version: response.version,
      engine: result.engine,
      refState: result.ref
    };
  } catch {
    return null;
  } finally {
    client.close();
  }
}
async function requestShutdown(entry) {
  let client;
  try {
    client = await DaemonClient.connect(entry);
  } catch {
    return false;
  }
  try {
    await client.read({ read: "shutdown" });
    return true;
  } catch (err) {
    return !(err instanceof WireError);
  } finally {
    client.close();
  }
}

// ../../arsumbris/au-engine-sdk/src/process.ts
import { spawn } from "node:child_process";
var DEFAULT_FORCE_AFTER_MS = 1500;
function lineSplitter(onLine) {
  let rest = "";
  return (chunk) => {
    rest += chunk.toString("utf8");
    const lines = rest.split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) if (line.length > 0) onLine(line);
  };
}
var DaemonSupervisor = class {
  child = null;
  childEntry = null;
  /** Plain callbacks: assign to receive the child's log lines and exit. */
  onLog = () => {
  };
  onExit = () => {
  };
  async status(entryPath) {
    const probe = await probeReady(entryPath);
    const running = probe !== null;
    let booting = false;
    if (!running) {
      const pid = readDaemonPid(entryPath);
      booting = pid !== null && pidAlive(pid);
    }
    return {
      running,
      booting,
      owned: this.child !== null,
      probe
    };
  }
  /**
   * Spawn a daemon over the entry repo as an owned child. Refuses when this
   * supervisor already owns one, or when any daemon already serves that entry
   * (one daemon per entry is the engine's contract).
   *
   * Resolves only once the spawn is confirmed: a bad binary path or a
   * permission error comes back as `{ ok: false, error }` (node's `'error'`
   * event, no process), so a consumer's Start command can show the specific
   * cause synchronously instead of discovering it later through `onExit`.
   * A daemon that spawns and then dies is a lifecycle event, surfaced via
   * `onExit` (probe readiness to confirm it actually came up).
   */
  async start(config) {
    if (this.child) {
      return { ok: false, error: "this supervisor already owns a running daemon child" };
    }
    const probe = await probeReady(config.entryPath);
    if (probe) {
      return { ok: false, error: "a daemon is already serving this entry" };
    }
    const child = config.env ? spawn(config.binaryPath, ["daemon", "start", config.entryPath], {
      env: { ...process.env, ...config.env }
    }) : spawn(config.binaryPath, ["daemon", "start", config.entryPath]);
    const outcome = await new Promise((resolve3) => {
      const settle = (result) => {
        child.removeListener("spawn", onSpawn);
        child.removeListener("error", onError);
        child.removeListener("exit", onEarlyExit);
        resolve3(result);
      };
      const onSpawn = () => settle({ ok: true });
      const onError = (err) => settle({ ok: false, error: `failed to spawn daemon: ${err.message}` });
      const onEarlyExit = (code) => settle({ ok: false, error: `daemon exited before it started (code ${code})` });
      child.once("spawn", onSpawn);
      child.once("error", onError);
      child.once("exit", onEarlyExit);
    });
    if (!outcome.ok) return outcome;
    this.child = child;
    this.childEntry = config.entryPath;
    let exited = false;
    const notifyExit = (code) => {
      if (exited) return;
      exited = true;
      this.detachStdio(child);
      this.child = null;
      this.childEntry = null;
      this.onExit(code);
    };
    child.stdout.on("data", lineSplitter((line) => this.onLog(line)));
    child.stderr.on("data", lineSplitter((line) => this.onLog(line)));
    child.on("error", (err) => {
      this.onLog(`daemon error: ${err.message}`);
      notifyExit(null);
    });
    child.on("exit", (code) => notifyExit(code));
    return { ok: true };
  }
  /**
   * Ask the daemon serving the entry repo to shut down via the socket. For an
   * owned child that outlives the graceful window, escalate to SIGKILL so
   * a hung daemon cannot strand the consumer. An unowned daemon has no PID
   * here, so the socket stays its only stop path.
   */
  async stop(entryPath, options) {
    const ownedChild = this.childEntry === entryPath ? this.child : null;
    if (ownedChild) this.detachStdio(ownedChild);
    const sent = await requestShutdown(entryPath);
    if (!ownedChild) {
      if (sent) return { ok: true };
      if (options?.auBinaryPath) return forceStopNonOwned(options.auBinaryPath, entryPath);
      return { ok: false, error: "no daemon reachable for this entry" };
    }
    const exited = await waitForExit(ownedChild, options?.forceAfterMs ?? DEFAULT_FORCE_AFTER_MS);
    if (!exited) {
      this.onLog("graceful shutdown timed out, sending SIGKILL");
      ownedChild.kill("SIGKILL");
    }
    return { ok: true };
  }
  /**
   * Best-effort teardown of an owned child, for consumer shutdown. Fires the
   * socket shutdown and, fire-and-forget, the same SIGKILL escalation.
   * Synchronous: the escalation timer is not awaited.
   */
  dispose(options) {
    if (this.child && this.childEntry) {
      void this.stop(this.childEntry, options);
    }
  }
  /**
   * Stop consuming the child's stdout/stderr pipes before it dies. PAUSING removes the flowing-mode read
   * (libuv `read_stop`) WITHOUT closing the read end — closing it would EPIPE the daemon's next write. This
   * avoids the macOS/libuv fault where an abrupt pipe close (a SIGKILL'd child) delivers a positive `nread`
   * to `Pipe.onStreamRead`, which builds an `ErrnoException` from it and throws `ERR_OUT_OF_RANGE` out of a
   * libuv callback — an UNCATCHABLE uncaught exception (a stream 'error' handler cannot see it, the throw is
   * in constructing the error). The only prevention is to not be reading when the pipe closes. Idempotent and
   * best-effort: a stream already ended is fine.
   */
  detachStdio(child) {
    for (const stream of [child.stdout, child.stderr]) {
      try {
        stream.removeAllListeners("data");
        stream.pause();
      } catch {
      }
    }
  }
};
function forceStopNonOwned(binaryPath, entryPath) {
  return new Promise((resolve3) => {
    const child = spawn(binaryPath, ["daemon", "stop", entryPath, "--force"], {
      stdio: ["ignore", "ignore", "pipe"]
    });
    let stderr = "";
    child.stderr?.on("data", (chunk) => {
      stderr += chunk.toString("utf8");
    });
    child.once(
      "error",
      (err) => resolve3({ ok: false, error: `failed to run 'au daemon stop --force': ${err.message}` })
    );
    child.once(
      "exit",
      (code) => resolve3(
        code === 0 ? { ok: true } : { ok: false, error: `'au daemon stop --force' exited ${code}${stderr.trim() ? `: ${stderr.trim()}` : ""}` }
      )
    );
  });
}
function waitForExit(child, ms) {
  if (child.exitCode !== null || child.signalCode !== null) return Promise.resolve(true);
  return new Promise((resolve3) => {
    const onExit = () => {
      clearTimeout(timer);
      resolve3(true);
    };
    const timer = setTimeout(() => {
      child.off("exit", onExit);
      resolve3(false);
    }, ms);
    child.once("exit", onExit);
  });
}

// ../../arsumbris/au-host/app/src/main/tool-paths.ts
var import_yaml = __toESM(require_dist());
import { spawnSync } from "node:child_process";
import * as fs2 from "node:fs";
import * as os2 from "node:os";
import * as path2 from "node:path";

// ../../arsumbris/au-host/app/src/main/device-paths.ts
function hostConfigDir() {
  return auDeviceDir("au-host", "config");
}
function hostDataDir() {
  return auDeviceDir("au-host", "data");
}
function engineConfigDir() {
  return auDeviceDir("au-engine", "config");
}

// ../../arsumbris/au-host/app/src/main/tool-paths.ts
var DEFAULT_NODE = "node";
var DEFAULT_NODE_ARGS = ["--experimental-strip-types"];
function pathsFile() {
  return path2.join(hostConfigDir(), "paths.yaml");
}
function suggestedPaths() {
  const arsumbris = path2.join(os2.homedir(), "arsumbris");
  return {
    auMcp: path2.join(arsumbris, "au-mcp", "src", "cli.ts")
  };
}
function asString(v) {
  return typeof v === "string" && v.trim().length > 0 ? v.trim() : void 0;
}
function asStringArray(v) {
  if (!Array.isArray(v)) return void 0;
  const out = v.filter((x) => typeof x === "string");
  return out.length === v.length ? out : void 0;
}
function asStringMap(v) {
  if (!v || typeof v !== "object" || Array.isArray(v)) return {};
  const out = {};
  for (const [k, val] of Object.entries(v)) {
    const s = asString(val);
    if (s) out[k] = s;
  }
  return out;
}
function loadToolPaths() {
  const file2 = pathsFile();
  const defaults = {
    node: DEFAULT_NODE,
    nodeArgs: DEFAULT_NODE_ARGS,
    binaries: {}
  };
  const suggested = suggestedPaths();
  let text;
  try {
    text = fs2.readFileSync(file2, "utf8");
  } catch {
    return { paths: defaults, file: file2, suggested };
  }
  let raw;
  try {
    const parsed = (0, import_yaml.parse)(text);
    if (parsed && typeof parsed === "object") raw = parsed;
    else return { paths: defaults, file: file2, suggested, problem: "paths.yaml is not a mapping" };
  } catch (err) {
    return { paths: defaults, file: file2, suggested, problem: `paths.yaml is not valid YAML: ${err instanceof Error ? err.message : String(err)}` };
  }
  return {
    file: file2,
    suggested,
    paths: {
      au: asString(raw.au),
      auMcp: asString(raw["au-mcp"]),
      binaries: asStringMap(raw.binaries),
      node: asString(raw.node) ?? DEFAULT_NODE,
      nodeArgs: asStringArray(raw["node-args"]) ?? DEFAULT_NODE_ARGS
    }
  };
}
function fileIsExecutable(p) {
  try {
    fs2.accessSync(p, fs2.constants.X_OK);
    return fs2.statSync(p).isFile();
  } catch {
    return false;
  }
}
function resolveAgentBinary(name) {
  const found = resolveOnPath(name);
  if (found) return found;
  const override = loadToolPaths().paths.binaries[name];
  return override && override.trim().length > 0 ? override : void 0;
}
var WELL_KNOWN_BIN_DIRS = [
  path2.join(os2.homedir(), ".cargo", "bin"),
  path2.join(os2.homedir(), ".local", "bin"),
  "/opt/homebrew/bin",
  "/usr/local/bin"
];
var cachedLoginPath;
function loginShellPath() {
  if (cachedLoginPath !== void 0) return cachedLoginPath ?? [];
  cachedLoginPath = null;
  if (process.platform !== "darwin") return [];
  const shell = process.env.SHELL;
  if (!shell) return [];
  try {
    const out = spawnSync(shell, ["-ilc", 'command -v echo >/dev/null; printf %s "$PATH"'], {
      encoding: "utf8",
      timeout: 2e3
    });
    if (out.status === 0 && typeof out.stdout === "string" && out.stdout.trim().length > 0) {
      cachedLoginPath = out.stdout.trim().split(path2.delimiter).filter(Boolean);
    }
  } catch {
  }
  return cachedLoginPath ?? [];
}
function resolveOnPath(name) {
  if (name.includes("/")) return fileIsExecutable(name) ? path2.resolve(name) : void 0;
  const search = (dirs) => dirs.map((dir) => path2.resolve(dir, name)).find(fileIsExecutable);
  const envPath = (process.env.PATH ?? "").split(path2.delimiter).filter(Boolean);
  return search(envPath) ?? search(loginShellPath()) ?? search(WELL_KNOWN_BIN_DIRS);
}
function resolveDaemonBinary() {
  const override = loadToolPaths().paths.au;
  if (override && override.trim().length > 0) return override.trim();
  return resolveOnPath("au");
}
function saveToolPaths(patch) {
  const file2 = pathsFile();
  let current = {};
  try {
    const parsed = (0, import_yaml.parse)(fs2.readFileSync(file2, "utf8"));
    if (parsed && typeof parsed === "object") current = parsed;
  } catch {
  }
  const set = (key, val) => {
    if (val === void 0) return;
    if (typeof val === "string" && val.trim() === "") delete current[key];
    else current[key] = val;
  };
  set("au", patch.au);
  set("au-mcp", patch.auMcp);
  set("node", patch.node);
  set("node-args", patch.nodeArgs);
  if (patch.binaries !== void 0) {
    const kept = Object.fromEntries(
      Object.entries(patch.binaries).filter(([, v]) => typeof v === "string" && v.trim().length > 0)
    );
    if (Object.keys(kept).length > 0) current.binaries = kept;
    else delete current.binaries;
  }
  fs2.mkdirSync(hostConfigDir(), { recursive: true });
  fs2.writeFileSync(file2, "# Per-machine arsumbris tool locations, read by au-host.\n" + (0, import_yaml.stringify)(current));
}
function ensurePathsFile() {
  const file2 = pathsFile();
  try {
    fs2.accessSync(file2);
  } catch {
    fs2.mkdirSync(hostConfigDir(), { recursive: true });
    fs2.writeFileSync(file2, pathsTemplate());
  }
  return file2;
}
function pathsTemplate() {
  const s = suggestedPaths();
  return `# Per-machine arsumbris tool locations, read by au-host.
# node defaults to PATH; set it only to override.
#
# au:       the au engine daemon binary. Resolved from PATH by default; set only to override
#           (an install script may seed it, e.g.  au: /usr/local/bin/au)
# au-mcp:   the au-mcp CLI entry (a .ts file, run under node)
# binaries: per-machine agent-binary overrides, keyed by name, ONLY when not on PATH
#           e.g.  binaries: { external_model: /opt/external_model/bin/external_model }
# (adapters are DISCOVERED \u2014 their folders come from the mcp.adapter type graph, not this file)
au-mcp: ${s.auMcp}
# node: node
# node-args: ['--experimental-strip-types']   # clear to [] on a node that strips by default
# binaries: {}
`;
}

// ../../arsumbris/au-host/app/src/main/daemon.ts
async function probeSchemaMismatch(entryPath) {
  let client;
  try {
    client = await DaemonClient.connect(entryPath);
  } catch {
    return void 0;
  }
  try {
    await client.read({ read: "lifecycle" });
    return void 0;
  } catch (err) {
    if (err instanceof WireSchemaMismatchError) {
      return { daemonSchema: err.actual, hostSchema: err.expected, message: err.message };
    }
    return void 0;
  } finally {
    client.close();
  }
}
function validateBinary(binaryPath) {
  if (!binaryPath || !binaryPath.trim()) {
    return "au engine binary not found. Install au onto PATH, set `au:` in paths.yaml, or choose its location.";
  }
  let stat;
  try {
    stat = fs3.statSync(binaryPath);
  } catch {
    return `daemon binary not found: ${binaryPath}`;
  }
  if (!stat.isFile()) return `daemon binary is not a file: ${binaryPath}`;
  try {
    fs3.accessSync(binaryPath, fs3.constants.X_OK);
  } catch {
    return `daemon binary is not executable: ${binaryPath}`;
  }
  return null;
}
var DaemonSupervisor2 = class {
  inner = new DaemonSupervisor();
  // The entry of the daemon child we currently own. The SDK tracks this internally but does not
  // expose WHICH entry, and its `stop(entry)` only reaches the owned child when `entry` matches.
  // We mirror it here so a workspace SWITCH can stop the previous workspace's daemon (below).
  ownedEntry = null;
  exitListener = () => {
  };
  constructor() {
    this.inner.onExit = (code) => {
      const exited = this.ownedEntry;
      this.ownedEntry = null;
      this.exitListener(code, exited);
    };
  }
  set onLog(listener) {
    this.inner.onLog = listener;
  }
  /** `entryPath` is the entry the exited child was serving (null if unknown), so a listener can
   *  tell whose death this was. See the constructor note. */
  set onExit(listener) {
    this.exitListener = listener;
  }
  async status(config) {
    const status = await this.inner.status(config.entryPath);
    const base = {
      running: status.running,
      booting: status.booting,
      ownedByFrame: status.owned,
      probe: status.probe,
      schemaVersion: WIRE_SCHEMA_VERSION
    };
    if (status.running) return base;
    const schemaMismatch = await probeSchemaMismatch(config.entryPath);
    return schemaMismatch ? { ...base, schemaMismatch } : base;
  }
  async start(config) {
    const binaryPath = this.effectiveBinary(config.binaryPath);
    const problem = validateBinary(binaryPath);
    if (problem) return { ok: false, error: problem };
    if (this.ownedEntry && this.ownedEntry !== config.entryPath) {
      this.inner.onLog(`switching workspace \u2014 stopping the daemon for ${this.ownedEntry}`);
      await this.inner.stop(this.ownedEntry, this.reclaimOptions(binaryPath));
      this.ownedEntry = null;
    }
    const r = await this.inner.start({
      binaryPath,
      entryPath: config.entryPath,
      ...config.trace ? { env: { AU_TRACE: "1" } } : {}
    });
    if (r.ok) this.ownedEntry = config.entryPath;
    return r;
  }
  async stop(config) {
    const r = await this.inner.stop(config.entryPath, this.reclaimOptions(this.effectiveBinary(config.binaryPath)));
    if (r.ok && this.ownedEntry === config.entryPath) this.ownedEntry = null;
    return r;
  }
  /**
   * The binary to spawn: the renderer's explicit `binaryPath` (the user's gate-UI / paths.yaml `au:`
   * choice) when set, else main-resolved from PATH (`resolveDaemonBinary`). So a fresh install with
   * `au` on PATH — or an install-seeded `paths.yaml au:` — starts with no manual step, while an
   * explicit configured path still wins. Empty string when nothing resolves (validated at the spawn).
   */
  effectiveBinary(configured) {
    const explicit = configured?.trim();
    if (explicit) return explicit;
    return resolveDaemonBinary() ?? "";
  }
  /** Non-owned reclaim needs a real `au` binary to shell `stop --force`. Only hand one over when the
   *  effective path is non-empty; an empty string would spawn nothing and mask the informative
   *  "no daemon reachable" with a spawn error. The path is validated at `start`, not here. */
  reclaimOptions(binaryPath) {
    return binaryPath && binaryPath.trim() ? { auBinaryPath: binaryPath } : void 0;
  }
  /** Best-effort graceful shutdown of an owned child, for app quit. */
  dispose() {
    this.inner.dispose();
  }
};

// ../../arsumbris/au-host/app/src/main/engine-connections.ts
import { isAbsolute, normalize, relative, sep } from "node:path";
function message(err) {
  return err instanceof Error ? err.message : String(err);
}
var CONNECT_TIMEOUT_MS = 2e3;
var EngineConnections = class {
  // One managed connection per entry: it eagerly connects, observes death and
  // auto-reconnects with backoff, and exposes the connection-state machine.
  // Reads/subscriptions acquire their client from it, and engine readiness is
  // simply its `connected` edge.
  managers = /* @__PURE__ */ new Map();
  // Per-entry consumer refcount (active subscriptions + ready-watchers). When it returns to
  // zero the managed connection is closed and evicted, so an entry that churned away (its
  // window/composition unmounted) stops its socket + perpetual reconnect backoff. One-shot
  // reads do not retain — in this app an active entry always holds a readiness watcher.
  refs = /* @__PURE__ */ new Map();
  /**
   * Readiness push hook, wired by main to the renderer. Fires on every
   * connection-state transition with `connected` as the ready flag, so a
   * projection re-fetches on the not-ready→ready edge (and learns of a drop).
   */
  onReadyChange = null;
  /** The managed connection for an entry, created (and started connecting) on first use. */
  manager(entryPath) {
    let mgr = this.managers.get(entryPath);
    if (!mgr) {
      mgr = manageConnection(() => DaemonClient.connect(entryPath));
      this.managers.set(entryPath, mgr);
      mgr.onStateChange((state) => this.onReadyChange?.(entryPath, state === "connected"));
    }
    return mgr;
  }
  /**
   * Resolve a connected client for an entry. Immediate when already connected;
   * otherwise awaits the in-flight connect but fails fast (rather than hanging
   * through the manager's backoff) when no daemon answers — preserving the
   * "no daemon reachable" read semantics.
   */
  async client(entryPath) {
    const mgr = this.manager(entryPath);
    if (mgr.client) return mgr.client;
    return Promise.race([
      mgr.acquire(),
      new Promise(
        (_, reject) => setTimeout(() => reject(new Error("connect timed out")), CONNECT_TIMEOUT_MS)
      )
    ]);
  }
  /**
   * Ensure an entry's connection is being managed (so readiness edges flow) and
   * report its current readiness. Called when the renderer starts watching.
   */
  watchReady(entryPath) {
    return this.manager(entryPath).state === "connected";
  }
  /** Pin an entry's managed connection (a subscription or ready-watcher started). */
  retainEntry(entryPath) {
    this.refs.set(entryPath, (this.refs.get(entryPath) ?? 0) + 1);
  }
  /** Release an entry pin; at zero, close + evict the manager so it stops reconnecting. */
  releaseEntry(entryPath) {
    const next = (this.refs.get(entryPath) ?? 0) - 1;
    if (next > 0) {
      this.refs.set(entryPath, next);
      return;
    }
    this.refs.delete(entryPath);
    const mgr = this.managers.get(entryPath);
    if (mgr) {
      mgr.close();
      this.managers.delete(entryPath);
    }
  }
  /**
   * The managed `DaemonClient` for an entry, typed as a `WireReader` — for the typed read helpers
   * (`readSubtypes`, …) that take a reader directly, e.g. adapter discovery. Reuses the same managed,
   * reconnecting connection as `read`; the caller only issues reads, never owns the client's lifecycle.
   */
  async wireReader(entryPath) {
    return this.client(entryPath);
  }
  async read(entryPath, request) {
    let client;
    try {
      client = await this.client(entryPath);
    } catch (err) {
      return { ok: false, error: `no daemon reachable for this entry (${message(err)})` };
    }
    try {
      const frame = await client.read(request);
      return frame.ready ? { ok: true, ready: true, version: frame.version, result: frame.result } : { ok: true, ready: false, version: frame.version, result: frame.result };
    } catch (err) {
      return { ok: false, error: message(err) };
    }
  }
  /**
   * Write a file through the engine's governed mutation channel (the `mutate`
   * verb), so writes are mediated and the engine re-derives. `filePath` follows the read address space: a
   * workspace-root-relative or absolute path. The channel is member-aware, so a
   * scattered member (the host's real topology) is reached by absolute path,
   * symmetric with reads.
   *
   * `expectedHash` is the read-before-write guard: the hash the caller last read
   * (from `readFile`'s `hash` or a prior write's `hash`). A mismatch is REJECTED
   * without writing and surfaces as `{ ok: false, conflict: { currentHash } }`
   * rather than clobbering. Absent means overwrite-regardless (a new file needs none).
   */
  async writeFile(entryPath, filePath, content, expectedHash) {
    return this.mutate(entryPath, (client) => client.writeFile(filePath, content, { expectedHash }));
  }
  /**
   * Move `from` to `to` and rewrite every inbound reference (`mutate: rename`). Same-repo only
   * (a cross-member move rejects) and a type-def file rejects — the engine's rename contract.
   */
  async rename(entryPath, from, to) {
    return this.mutate(entryPath, (client) => client.rename(from, to));
  }
  /**
   * Read a file through the daemon's `content` read. An absent file maps to a not-ok read.
   * The response includes the source and its content hash together, providing the `expected_hash`
   * write guard whenever the file is readable, including while the daemon is deriving.
   */
  async readFile(entryPath, filePath) {
    let client;
    try {
      client = await this.client(entryPath);
    } catch (err) {
      return { ok: false, error: `no daemon reachable for this entry (${message(err)})` };
    }
    try {
      const content = await readContent(client, filePath);
      if (!("ready" in content)) return { ok: false, error: content.error };
      if (!content.ready) return { ok: false, error: "engine is deriving; retry once ready" };
      if (content.result === null) return { ok: false, error: "file does not exist" };
      return { ok: true, content: content.result.text, hash: content.result.hash };
    } catch (err) {
      return { ok: false, error: message(err) };
    }
  }
  /**
   * Resolve a `file*` target (a wikilink target, repo-relative path, or discovered absolute path; no `[[ ]]`)
   * to its absolute on-disk path via the engine's `resolve_target` read. Returns null
   * when it does not resolve, is ambiguous, the daemon is deriving, or is unreachable —
   * never throws. The engine only resolves within-workspace files, so this doubles as
   * the containment for the asset-serving scheme.
   */
  async resolveTarget(entryPath, target) {
    try {
      const client = await this.client(entryPath);
      let reference = target;
      const absolute = isAbsolute(target) ? normalize(target) : null;
      if (absolute !== null) {
        const owner = await readResolveMember(client, absolute);
        if (!("ready" in owner) || !owner.ready || !owner.result) return null;
        const local = relative(owner.result.root, absolute);
        if (!local || local === ".." || local.startsWith(`..${sep}`) || isAbsolute(local)) return null;
        reference = `${local.split(sep).join("/")}::${owner.result.repo}`;
      }
      const result = await readResolveTarget(client, reference);
      if (!("ready" in result) || !result.ready) return null;
      if (absolute !== null && (!result.result || normalize(result.result.path) !== absolute)) return null;
      return result.result?.path ?? null;
    } catch {
      return null;
    }
  }
  /** Whether a file exists, via the `content` read (`null` = absent). */
  async fileExists(entryPath, filePath) {
    try {
      const client = await this.client(entryPath);
      const result = await readContent(client, filePath);
      return "ready" in result && result.ready && result.result !== null;
    } catch {
      return false;
    }
  }
  /**
   * Delete a file through the governed mutation channel (`mutate: delete_file`),
   * member-aware like `writeFile`. `expectedHash`
   * is the same read-before-write guard (a mismatch rejects as a conflict, no delete).
   */
  async deleteFile(entryPath, filePath, expectedHash) {
    return this.mutate(entryPath, (client) => client.deleteFile(filePath, { expectedHash }));
  }
  /**
   * Re-scope a member's file scope through the governed `set_ignores` mutation:
   * replace the member `root`'s `.auignore` lines with `patterns` (a FULL
   * replacement; an empty list removes the file, reverting to the default
   * excludes). A CONFIG-sort mutation (it edits which content enters the graph,
   * not graph content), so the envelope is delete-style with a null `hash`; the
   * re-scope runs before the response, so the returned `version` already reflects
   * the new scope. Relaxed integrity: it MAY orphan references (advisory
   * diagnostics, never a rejection); a non-member `root` or a malformed pattern
   * rejects with no write.
   */
  async setIgnores(entryPath, root, patterns) {
    return this.mutate(entryPath, (client) => client.setIgnores(root, patterns));
  }
  /**
   * Register (or update) a repo's device-global location: write `name`→`{ path, remote? }`
   * into `~/.arsumbris/au-engine/config/repos.yaml` and rebuild so a newly-locatable member mounts.
   * The schema-12 folder-picker bootstrap for a `peer-unmounted` dependency. A CONFIG-sort mutation over a device-global file, so
   * NO git commit; it answers a distinct `registered` frame (echoed name/path + post-rebuild
   * version). A reject the connection survives (invalid name, `dependency-identity-conflict`,
   * an unreadable/absent `repo.yaml` at `path`) maps to `{ ok: false, error }`.
   */
  async register(entryPath, name, path13, remote) {
    let client;
    try {
      client = await this.client(entryPath);
    } catch (err) {
      return { ok: false, error: `no daemon reachable for this entry (${message(err)})` };
    }
    try {
      const outcome = await client.register(name, path13, remote);
      return outcome.ok ? { ok: true, name: outcome.result.name, path: outcome.result.path, version: outcome.result.version } : { ok: false, error: outcome.error };
    } catch (err) {
      return { ok: false, error: message(err) };
    }
  }
  /**
   * Read the per-user device-global engine-schema files (`repos.yaml` / `workspaces.yaml`)
   * with their field-shape diagnostics — the "where do my repos resolve on this machine" view,
   * and the first-run detector (a null/absent `repos` means no device registry yet).
   */
  async readDeviceConfig(entryPath) {
    let client;
    try {
      client = await this.client(entryPath);
    } catch (err) {
      return { ok: false, error: `no daemon reachable for this entry (${message(err)})` };
    }
    try {
      const res = await readDeviceConfig(client);
      if (!("ready" in res)) return { ok: false, error: res.error };
      if (!res.ready) return { ok: false, error: "engine is deriving; retry once ready" };
      return { ok: true, config: res.result };
    } catch (err) {
      return { ok: false, error: message(err) };
    }
  }
  /** Shared mutation plumbing: resolve the client, map `TypedMutate` to a result. */
  async mutate(entryPath, run3) {
    let client;
    try {
      client = await this.client(entryPath);
    } catch (err) {
      return { ok: false, error: `no daemon reachable for this entry (${message(err)})` };
    }
    try {
      const outcome = await run3(client);
      if ("ready" in outcome) {
        if (!outcome.ready) return { ok: false, error: "engine is deriving; retry once ready" };
        return { ok: true, version: outcome.version, hash: outcome.result.hash ?? void 0 };
      }
      const currentHash = outcome.detail?.current_hash;
      return currentHash !== void 0 ? { ok: false, error: outcome.error, conflict: { currentHash } } : { ok: false, error: outcome.error };
    } catch (err) {
      return { ok: false, error: message(err) };
    }
  }
  /**
   * Open a subscription, delivering normalized events.
   * Returns a detach function. A dead connection ends the subscription
   * with a `closed` event; re-subscribing is the consumer's move.
   */
  async subscribe(entryPath, request, onEvent) {
    let client;
    try {
      client = await this.client(entryPath);
    } catch (err) {
      onEvent({
        kind: "closed",
        error: `no daemon reachable for this entry (${message(err)})`,
        reason: "transient"
      });
      return () => {
      };
    }
    this.retainEntry(entryPath);
    let detached = false;
    const detach = toTypedSubscriber(client).subscribe(request, (event) => {
      if (!detached) onEvent(event);
    });
    return () => {
      if (detached) return;
      detached = true;
      detach();
      this.releaseEntry(entryPath);
    };
  }
  dispose() {
    for (const mgr of this.managers.values()) mgr.close();
    this.managers.clear();
  }
};

// ../../arsumbris/au-host/app/src/main/view-state-store.ts
import * as fs4 from "node:fs";
import * as path3 from "node:path";
function viewStateFile() {
  return path3.join(hostDataDir(), "view-state.json");
}
var MAX_ENTRIES = 1e3;
var FLUSH_DEBOUNCE_MS = 400;
var ViewStateStore = class {
  store = null;
  // lazily loaded on first access.
  flushTimer = null;
  load() {
    if (this.store) return this.store;
    try {
      this.store = JSON.parse(fs4.readFileSync(viewStateFile(), "utf8"));
    } catch {
      this.store = {};
    }
    return this.store;
  }
  /** Schedule a debounced disk write (frequent cursor moves coalesce into one flush). */
  scheduleFlush() {
    if (this.flushTimer) return;
    this.flushTimer = setTimeout(() => {
      this.flushTimer = null;
      this.flushNow();
    }, FLUSH_DEBOUNCE_MS);
  }
  /** Write the in-memory store to disk now (best-effort; a failure never breaks the host). */
  flushNow() {
    if (!this.store) return;
    try {
      fs4.mkdirSync(path3.dirname(viewStateFile()), { recursive: true });
      fs4.writeFileSync(viewStateFile(), JSON.stringify(this.store));
    } catch {
    }
  }
  /** Evict least-recently-used entries until within MAX_ENTRIES. */
  evict(store) {
    const all = [];
    for (const [comp, nodes] of Object.entries(store))
      for (const [node, subs] of Object.entries(nodes))
        for (const [sub, entry] of Object.entries(subs)) all.push({ comp, node, sub, t: entry.t });
    if (all.length <= MAX_ENTRIES) return;
    all.sort((a, b) => a.t - b.t);
    for (const e of all.slice(0, all.length - MAX_ENTRIES)) {
      delete store[e.comp]?.[e.node]?.[e.sub];
      if (store[e.comp]?.[e.node] && Object.keys(store[e.comp][e.node]).length === 0) delete store[e.comp][e.node];
      if (store[e.comp] && Object.keys(store[e.comp]).length === 0) delete store[e.comp];
    }
  }
  /** One composition's entire node->sub->value subtree, for a renderer to hydrate its cache. */
  loadComposition(comp) {
    const nodes = this.load()[comp] ?? {};
    const out = {};
    for (const [node, subs] of Object.entries(nodes)) {
      out[node] = {};
      for (const [sub, entry] of Object.entries(subs)) out[node][sub] = entry.v;
    }
    return out;
  }
  /** One (composition, node) subtree of sub->value, for a renderer to REFRESH a single pane's slot from the
   *  authoritative store on mount. A pane MOVED into an already-open window lands in a renderer whose cache
   *  was hydrated at ITS boot and predates the pane's latest state; the destination refreshes just this node
   *  so restore reads authoritative truth rather than the stale local cache. */
  loadNode(comp, node) {
    const subs = this.load()[comp]?.[node] ?? {};
    const out = {};
    for (const [sub, entry] of Object.entries(subs)) out[sub] = entry.v;
    return out;
  }
  /** Write one (composition, node, subKey) value; refresh recency, cap, schedule a flush. */
  set(comp, node, sub, value) {
    const store = this.load();
    ((store[comp] ??= {})[node] ??= {})[sub] = { v: value, t: Date.now() };
    this.evict(store);
    this.scheduleFlush();
  }
  /** Drop a composition's entries whose node is NOT live (removed from the saved layout / transient previews). */
  prune(comp, liveNodeIds) {
    const store = this.load();
    const nodes = store[comp];
    if (!nodes) return;
    const live = new Set(liveNodeIds);
    let changed = false;
    for (const node of Object.keys(nodes)) {
      if (!live.has(node)) {
        delete nodes[node];
        changed = true;
      }
    }
    if (Object.keys(nodes).length === 0) delete store[comp];
    if (changed) this.scheduleFlush();
  }
  /** Drop every entry for a composition (it was deleted). */
  drop(comp) {
    const store = this.load();
    if (!(comp in store)) return;
    delete store[comp];
    this.scheduleFlush();
  }
  /** Flush pending writes on app quit (so the last cursor position survives a restart). */
  dispose() {
    if (this.flushTimer) {
      clearTimeout(this.flushTimer);
      this.flushTimer = null;
    }
    this.flushNow();
  }
};

// ../../arsumbris/au-host/app/src/main/host-recents.ts
var import_yaml2 = __toESM(require_dist());
import * as fs5 from "node:fs";
import * as path4 from "node:path";

// ../../arsumbris/au-host/app/src/main/gate-inspect.ts
import { statSync as statSync3 } from "node:fs";
import { join as join4 } from "node:path";
var REPO_MARKER = join4(".arsumbris", "repo.yaml");
function statSafe(p) {
  try {
    return statSync3(p);
  } catch {
    return void 0;
  }
}
function isFolderRepo(dir) {
  return statSafe(join4(dir, REPO_MARKER))?.isFile() ?? false;
}
function inspectGate(target) {
  const t = (target ?? "").trim();
  const problems = [];
  if (!t) return { root: "", ok: false, notARepo: false, problems: ["select a workspace folder"] };
  const st = statSafe(t);
  if (!st) {
    problems.push(`folder not found: ${t}`);
    return { root: t, ok: false, notARepo: false, problems };
  }
  if (!st.isDirectory()) {
    problems.push(
      "that is a file \u2014 pick the FOLDER. The daemon enters on a folder-repo (a directory with .arsumbris/repo.yaml); a *.au-workspace.yaml file entry is no longer accepted."
    );
    return { root: t, ok: false, notARepo: false, problems };
  }
  if (!isFolderRepo(t)) {
    return { root: t, ok: false, notARepo: true, problems: [] };
  }
  return { root: t, ok: true, notARepo: false, problems };
}

// ../../arsumbris/au-host/app/src/main/host-recents.ts
function recentsFile() {
  return path4.join(hostConfigDir(), "recents.yaml");
}
function now() {
  return Date.now();
}
function readRaw() {
  let text;
  try {
    text = fs5.readFileSync(recentsFile(), "utf8");
  } catch {
    return [];
  }
  let parsed;
  try {
    parsed = (0, import_yaml2.parse)(text);
  } catch {
    return [];
  }
  const list = parsed && typeof parsed === "object" ? parsed.workspaces : void 0;
  if (!Array.isArray(list)) return [];
  const out = [];
  for (const item of list) {
    if (!item || typeof item !== "object") continue;
    const w = item;
    if (typeof w.root !== "string") continue;
    const comps = Array.isArray(w.compositions) ? w.compositions.filter((c) => !!c && typeof c === "object" && typeof c.path === "string").map((c) => ({ path: c.path, lastOpened: typeof c.lastOpened === "number" ? c.lastOpened : 0 })) : [];
    out.push({
      root: w.root,
      lastOpened: typeof w.lastOpened === "number" ? w.lastOpened : 0,
      compositions: comps
    });
  }
  return out;
}
function write(list) {
  try {
    fs5.mkdirSync(path4.dirname(recentsFile()), { recursive: true });
    fs5.writeFileSync(recentsFile(), "# au-host launcher recents (local, per-machine; safe to delete).\n" + (0, import_yaml2.stringify)({ workspaces: list }));
  } catch {
  }
}
var byRecent = (a, b) => b.lastOpened - a.lastOpened;
function listWorkspaces() {
  const list = readRaw();
  const live = list.filter((w) => {
    try {
      return fs5.existsSync(w.root);
    } catch {
      return false;
    }
  });
  if (live.length !== list.length) write(live);
  return [...live].sort(byRecent).map((w) => ({
    ...w,
    stale: !isFolderRepo(w.root),
    compositions: [...w.compositions ?? []].sort(byRecent)
  }));
}
function touchWorkspace(ws) {
  const list = readRaw();
  const existing = list.find((w) => w.root === ws.root);
  if (existing) {
    existing.lastOpened = now();
  } else {
    list.push({ root: ws.root, lastOpened: now(), compositions: [] });
  }
  write(list);
}
function listCompositions(root) {
  const ws = readRaw().find((w) => w.root === root);
  return ws ? [...ws.compositions ?? []].sort(byRecent) : [];
}
function touchComposition(root, compositionPath) {
  const list = readRaw();
  const ws = list.find((w) => w.root === root);
  if (!ws) return;
  ws.compositions ??= [];
  const comp = ws.compositions.find((c) => c.path === compositionPath);
  if (comp) comp.lastOpened = now();
  else ws.compositions.push({ path: compositionPath, lastOpened: now() });
  write(list);
}

// ../../arsumbris/au-host/app/src/main/gate-create.ts
var import_yaml3 = __toESM(require_dist());
import { execFileSync } from "node:child_process";
import { existsSync as existsSync2, mkdirSync as mkdirSync4, readdirSync, readFileSync as readFileSync5, statSync as statSync4, writeFileSync as writeFileSync4 } from "node:fs";
import * as path5 from "node:path";
var BUNDLES = ["host-bundle", "mcp-bundle"];
function readRepoDeps(repoPath) {
  try {
    const doc = (0, import_yaml3.parse)(readFileSync5(path5.join(repoPath, ".arsumbris", "repo.yaml"), "utf8"));
    const deps = Array.isArray(doc?.deps) ? doc.deps : [];
    return deps.map((d) => d?.name).filter((n) => typeof n === "string");
  } catch {
    return [];
  }
}
function discoverClosure(located) {
  const needed = new Set(BUNDLES);
  const queue = [...BUNDLES];
  while (queue.length > 0) {
    const name = queue.shift();
    const at = located[name];
    if (!at) continue;
    for (const dep of readRepoDeps(at)) {
      if (!needed.has(dep)) {
        needed.add(dep);
        queue.push(dep);
      }
    }
  }
  const members = [...needed].sort().map((name) => ({
    name,
    path: located[name] ?? null,
    deps: located[name] ? readRepoDeps(located[name]) : []
  }));
  const missing = members.filter((m) => m.path === null).map((m) => m.name);
  return { roots: [...BUNDLES], members, missing, allLocated: missing.length === 0 };
}
var SKIP_DIRS = /* @__PURE__ */ new Set(["node_modules", ".git", "dist", "target", ".cache", "out"]);
function looksLikeRepo(dir) {
  return existsSync2(path5.join(dir, "package.json")) || existsSync2(path5.join(dir, "type")) || existsSync2(path5.join(dir, ".arsumbris"));
}
function scanFor(folder, names2) {
  const dir = (folder ?? "").trim();
  const wanted = new Set(names2);
  const found = /* @__PURE__ */ new Map();
  const walk = (at, depth) => {
    if (depth > 6) return;
    let entries;
    try {
      entries = readdirSync(at, { withFileTypes: true });
    } catch {
      return;
    }
    for (const e of entries) {
      if (!e.isDirectory() || SKIP_DIRS.has(e.name) || e.name.startsWith(".")) continue;
      const child = path5.join(at, e.name);
      if (wanted.has(e.name) && looksLikeRepo(child)) {
        const arr = found.get(e.name) ?? [];
        if (!arr.includes(child)) arr.push(child);
        found.set(e.name, arr);
      }
      walk(child, depth + 1);
    }
  };
  if (dir) walk(dir, 0);
  return [...found].flatMap(([name, paths]) => paths.map((p) => ({ name, path: p })));
}
function deviceReposPath() {
  return path5.join(engineConfigDir(), "repos.yaml");
}
function registerLocations(entries) {
  const reposPath = deviceReposPath();
  let doc = { repos: [] };
  if (existsSync2(reposPath)) {
    try {
      doc = (0, import_yaml3.parse)(readFileSync5(reposPath, "utf8")) || { repos: [] };
    } catch {
      doc = { repos: [] };
    }
  }
  const byName = new Map((doc.repos ?? []).map((r) => [r.name, r]));
  for (const e of entries) byName.set(e.name, { ...byName.get(e.name), name: e.name, path: e.path });
  const merged = {
    repos: [...byName.values()].sort((a, b) => a.name.localeCompare(b.name))
  };
  mkdirSync4(path5.dirname(reposPath), { recursive: true });
  writeFileSync4(
    reposPath,
    "# Per-user device-global location registry (au.engine.repos): repo name -> local path on this\n# machine. Written by au-host create-workspace + the engine `register` mutation. Not committed.\n" + (0, import_yaml3.stringify)(merged)
  );
}
var REPO_TYPE = "au.engine.repo::au-engine";
var WORKSPACE_TYPE = "au.engine.workspace::au-engine";
function scaffoldRepoYaml(memberRoot, name, description) {
  const regPath = path5.join(memberRoot, ".arsumbris", "repo.yaml");
  if (existsSync2(regPath)) return;
  mkdirSync4(path5.dirname(regPath), { recursive: true });
  writeFileSync4(
    regPath,
    (0, import_yaml3.stringify)(description ? { type: REPO_TYPE, name, description } : { type: REPO_TYPE, name })
  );
}
function validName(name) {
  return /^[A-Za-z0-9._-]+$/.test(name);
}
function initGitRepo(folder, name) {
  if (existsSync2(path5.join(folder, ".git"))) return;
  try {
    const git = (args) => {
      execFileSync("git", args, { cwd: folder, stdio: "ignore" });
    };
    git(["init"]);
    git(["add", "-A"]);
    git([
      "-c",
      "user.name=au-host",
      "-c",
      "user.email=au-host@arsumbris.ai",
      "commit",
      "-m",
      `Initialize ${name} workspace`
    ]);
  } catch (e) {
    console.warn(
      `[create-workspace] git init failed for ${folder}; created without version control (refactors will be unavailable until it is a git repo):`,
      e instanceof Error ? e.message : e
    );
  }
}
function scaffoldWorkspaceYaml(entryRoot, name, discover = BUNDLES) {
  const wsPath = path5.join(entryRoot, ".arsumbris", "workspace.yaml");
  if (existsSync2(wsPath)) return;
  mkdirSync4(path5.dirname(wsPath), { recursive: true });
  writeFileSync4(
    wsPath,
    `# ${name} workspace composition (au.engine.workspace).
# edit:     what you AUTHOR (mounted live). Must list this repo itself.
# discover: mounted for type-discovery, pinned. The framework lives here, NOT in repo.yaml deps.
` + (0, import_yaml3.stringify)({ type: WORKSPACE_TYPE, edit: [name], discover })
  );
}
function scaffoldEntry(dir, rawName) {
  const folder = (dir ?? "").trim();
  if (!folder) return { ok: false, error: "pick a folder" };
  let st;
  try {
    st = statSync4(folder);
  } catch {
    return { ok: false, error: `folder not found: ${folder}` };
  }
  if (!st.isDirectory()) return { ok: false, error: "that is a file \u2014 pick a folder" };
  const name = (rawName ?? path5.basename(folder)).trim();
  if (!validName(name)) {
    return { ok: false, error: `'${name}' is not a usable repo name \u2014 letters, numbers, and . _ - only` };
  }
  try {
    scaffoldRepoYaml(folder, name);
    scaffoldWorkspaceYaml(folder, name);
    initGitRepo(folder, name);
    registerLocations([{ name, path: folder }]);
    return { ok: true, entryPath: folder };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  }
}
function createWorkspace(dir, rawName, located = []) {
  const folder = (dir ?? "").trim();
  const name = (rawName ?? "").trim();
  if (!folder) return { ok: false, error: "pick a folder" };
  if (!name) return { ok: false, error: "name the workspace" };
  if (!validName(name)) return { ok: false, error: "name may contain only letters, numbers, and . _ -" };
  let st;
  try {
    st = statSync4(folder);
  } catch {
    return { ok: false, error: `folder not found: ${folder}` };
  }
  if (!st.isDirectory()) return { ok: false, error: "that is a file \u2014 pick a folder" };
  if (existsSync2(path5.join(folder, ".arsumbris", "repo.yaml"))) {
    return { ok: false, error: "that folder is already an arsumbris repo \u2014 open it instead of creating over it." };
  }
  try {
    scaffoldRepoYaml(folder, name);
    scaffoldWorkspaceYaml(folder, name);
    initGitRepo(folder, name);
    registerLocations([{ name, path: folder }, ...located.map((d) => ({ name: d.name, path: d.path }))]);
    return { ok: true, entryPath: folder };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  }
}
function stringList(doc, key) {
  const v = doc?.[key];
  return Array.isArray(v) ? v.filter((p) => typeof p === "string") : [];
}
function declaredMembers(entryDir) {
  const read = (p) => {
    try {
      return (0, import_yaml3.parse)(readFileSync5(p, "utf8"));
    } catch {
      return null;
    }
  };
  const repoDoc = read(path5.join(entryDir, ".arsumbris", "repo.yaml"));
  const wsDoc = read(path5.join(entryDir, ".arsumbris", "workspace.yaml"));
  const self = typeof repoDoc?.name === "string" ? repoDoc.name : null;
  const deps = (Array.isArray(repoDoc?.deps) ? repoDoc.deps : []).map((d) => d?.name).filter((n) => typeof n === "string");
  const all = [...stringList(wsDoc, "edit"), ...stringList(wsDoc, "discover"), ...deps];
  return [...new Set(all)].filter((n) => n !== self);
}
function deviceLocatedNames() {
  try {
    const doc = (0, import_yaml3.parse)(readFileSync5(deviceReposPath(), "utf8"));
    const repos = Array.isArray(doc?.repos) ? doc.repos : [];
    return new Set(repos.map((r) => r?.name).filter((n) => typeof n === "string"));
  } catch {
    return /* @__PURE__ */ new Set();
  }
}
function missingLocations(entry) {
  const located = deviceLocatedNames();
  return declaredMembers(entry).filter((name) => !located.has(name));
}
function locateMembers(entries) {
  try {
    registerLocations(entries.map((e) => ({ name: e.name, path: e.path })));
    return { ok: true };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  }
}

// ../../arsumbris/au-host/app/src/main/workspace-templates.ts
var import_yaml4 = __toESM(require_dist());
import { cpSync, existsSync as existsSync3, lstatSync, mkdirSync as mkdirSync5, mkdtempSync, readFileSync as readFileSync6, readdirSync as readdirSync2, realpathSync as realpathSync2, renameSync, rmSync, rmdirSync, writeFileSync as writeFileSync5 } from "node:fs";
import path6 from "node:path";
function document(file2, missing = {}) {
  if (!existsSync3(file2)) return missing;
  const value = (0, import_yaml4.parse)(readFileSync6(file2, "utf8"));
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error(`Cannot read configuration: ${file2}`);
  return value;
}
function rows(doc, key) {
  if (doc[key] === void 0) return [];
  if (!Array.isArray(doc[key]) || doc[key].some((v) => !v || typeof v !== "object" || Array.isArray(v))) throw new Error(`Invalid ${key} list`);
  return doc[key];
}
function names(value) {
  if (value === void 0) return [];
  if (!Array.isArray(value) || value.some((v) => typeof v !== "string")) throw new Error("Invalid workspace member list");
  return value;
}
function templateFolder(source, relative3) {
  if (!relative3 || path6.isAbsolute(relative3)) throw new Error("Template path must be relative");
  const root = realpathSync2(source);
  const folder = realpathSync2(path6.resolve(root, relative3));
  if (!folder.startsWith(root + path6.sep)) throw new Error("Template must be inside its source folder");
  return folder;
}
function preview(value, depth = 0) {
  if (!value || typeof value !== "object" || depth > 4) return void 0;
  const p = value;
  const children = Array.isArray(p.children) ? p.children.slice(0, 8).map((child) => preview(child, depth + 1)).filter((child) => !!child) : void 0;
  return {
    axis: p.axis === "column" ? "column" : "row",
    children,
    label: typeof p.label === "string" ? p.label.slice(0, 80) : void 0,
    kind: typeof p.kind === "string" && ["tree", "document", "list", "terminal", "empty"].includes(p.kind) ? p.kind : "empty",
    weight: typeof p.weight === "number" && Number.isFinite(p.weight) ? Math.max(0.1, Math.min(20, p.weight)) : 1
  };
}
function readTemplate(source, entry) {
  if (typeof entry.path !== "string" || typeof entry.name !== "string" || typeof entry.description !== "string") throw new Error("Template needs a path, name and description");
  if (entry.initialComposition !== void 0 && (typeof entry.initialComposition !== "string" || !/^\[\[[^\]\r\n]+\]\]$/.test(entry.initialComposition))) throw new Error("Initial composition must be a composition wikilink");
  const folder = templateFolder(source, entry.path);
  const repo = document(path6.join(folder, ".arsumbris/repo.yaml"));
  const workspace = document(path6.join(folder, ".arsumbris/workspace.yaml"));
  if (typeof repo.name !== "string" || !names(workspace.edit).includes(repo.name)) throw new Error("Template must declare its own workspace identity");
  return {
    path: entry.path,
    name: entry.name,
    description: entry.description,
    source,
    initialComposition: entry.initialComposition,
    highlights: Array.isArray(entry.highlights) ? entry.highlights.filter((v) => typeof v === "string").slice(0, 6) : void 0,
    packages: [.../* @__PURE__ */ new Set([...rows(repo, "deps").flatMap((dep) => typeof dep.name === "string" ? [dep.name] : []), ...names(workspace.edit).filter((name) => name !== repo.name), ...names(workspace.discover)])],
    preview: preview(entry.preview),
    members: ["edit", "discover"].flatMap((role) => names(workspace[role]).filter((name) => name !== repo.name).map((name) => ({ name, role })))
  };
}
function discoverWorkspaceTemplates(paths) {
  const result = { templates: [], sources: [], warnings: [] };
  try {
    for (const entry of rows(document(path6.join(paths.engineConfig, "repos.yaml")), "repos")) {
      if (typeof entry.name !== "string" || typeof entry.path !== "string") throw new Error("Invalid located repository");
      let description;
      try {
        const repo = document(path6.join(entry.path, ".arsumbris/repo.yaml"));
        if (typeof repo.description === "string") description = repo.description;
      } catch {
      }
      result.sources.push({ name: entry.name, path: entry.path, description });
    }
  } catch (e) {
    result.warnings.push(String(e));
  }
  try {
    for (const source of rows(document(path6.join(paths.hostConfig, "workspace-template-repos.yaml")), "repos")) {
      try {
        if (typeof source.path !== "string" || !path6.isAbsolute(source.path)) throw new Error("Template source needs an absolute path");
        const manifest = path6.join(source.path, "workspace-templates.yaml");
        if (!existsSync3(manifest)) throw new Error(`Missing template list: ${source.path}`);
        for (const entry of rows(document(manifest), "templates")) {
          try {
            result.templates.push(readTemplate(source.path, entry));
          } catch (e) {
            result.warnings.push(`${source.path}: ${String(e)}`);
          }
        }
      } catch (e) {
        result.warnings.push(String(e));
      }
    }
  } catch (e) {
    result.warnings.push(String(e));
  }
  return result;
}
function assertCopyable(folder) {
  for (const entry of readdirSync2(folder)) {
    const file2 = path6.join(folder, entry), stat = lstatSync(file2);
    if (stat.isSymbolicLink() || !stat.isFile() && !stat.isDirectory()) throw new Error(`Template contains a link or special file: ${entry}`);
    if (stat.isDirectory()) assertCopyable(file2);
  }
}
function materializeWorkspace(paths, request) {
  let staging;
  try {
    const name = request.name.trim();
    if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name)) throw new Error("Use a name starting with a letter or number, followed by letters, numbers, dots, dashes or underscores.");
    const parent = realpathSync2(request.parent);
    if (!lstatSync(parent).isDirectory()) throw new Error("Choose a folder for your workspace");
    const target = path6.join(parent, name);
    if (existsSync3(target)) throw new Error("That folder already exists. Choose another name or open it instead.");
    const catalog = discoverWorkspaceTemplates(paths);
    const template = request.template && catalog.templates.find((t) => t.source === request.template?.source && t.path === request.template.path);
    if (request.template && !template) throw new Error("This starter is no longer available. Choose another starter.");
    if (!request.template && catalog.templates.length) throw new Error("Choose a starter before creating your workspace.");
    const reposFile = path6.join(paths.engineConfig, "repos.yaml"), workspacesFile = path6.join(paths.engineConfig, "workspaces.yaml");
    const repos = document(reposFile), workspaces = document(workspacesFile);
    const repoRows = rows(repos, "repos"), workspaceRows = rows(workspaces, "workspaces");
    if (repoRows.some((r) => r.name === name) || workspaceRows.some((r) => (r.name ?? (typeof r.path === "string" ? path6.basename(r.path) : void 0)) === name)) throw new Error("That workspace name is already registered. Choose another name.");
    const located = new Map(repoRows.map((r) => [r.name, r.path]));
    for (const extra of request.extras) if (!located.has(extra.name) || !["edit", "discover"].includes(extra.role)) throw new Error("A selected source is no longer available.");
    staging = mkdtempSync(path6.join(parent, ".au-create-"));
    if (template) {
      const source = templateFolder(template.source, template.path);
      assertCopyable(source);
      cpSync(source, staging, { recursive: true, force: false, errorOnExist: true });
    } else {
      mkdirSync5(path6.join(staging, ".arsumbris"));
      writeFileSync5(path6.join(staging, ".arsumbris/repo.yaml"), (0, import_yaml4.stringify)({ type: "au.engine.repo::au-engine", name }));
      writeFileSync5(path6.join(staging, ".arsumbris/workspace.yaml"), (0, import_yaml4.stringify)({ type: "au.engine.workspace::au-engine", edit: [name], discover: ["host-bundle", "mcp-bundle"] }));
    }
    const repoFile = path6.join(staging, ".arsumbris/repo.yaml"), workspaceFile = path6.join(staging, ".arsumbris/workspace.yaml");
    const repo = document(repoFile), workspace = document(workspaceFile), previousName = repo.name;
    repo.name = name;
    workspace.edit = names(workspace.edit).map((member) => member === previousName ? name : member);
    const declared = /* @__PURE__ */ new Set([...names(workspace.edit), ...names(workspace.discover)]);
    for (const extra of request.extras) {
      if (declared.has(extra.name)) continue;
      workspace[extra.role] = [...names(workspace[extra.role]), extra.name];
      declared.add(extra.name);
    }
    const startupFile = path6.join(staging, "workspace-startup.yaml");
    const startup = existsSync3(startupFile) ? document(startupFile) : { type: "workspace-startup::au-host-sdk" };
    if (startup.type !== "workspace-startup::au-host-sdk") throw new Error("workspace-startup.yaml must declare workspace-startup::au-host-sdk.");
    if (template?.initialComposition !== void 0) {
      if (startup.initialComposition !== void 0 && startup.initialComposition !== template.initialComposition) throw new Error("The manifest and workspace-startup.yaml declare different initial compositions.");
      startup.initialComposition = template.initialComposition;
    }
    if (startup.initialComposition !== void 0) {
      if (typeof startup.initialComposition !== "string" || !/^\[\[[^\]\r\n]+\]\]$/.test(startup.initialComposition)) throw new Error("Initial composition must be a composition wikilink");
      const selfQualifier = `::${previousName}]]`;
      if (startup.initialComposition.endsWith(selfQualifier)) startup.initialComposition = startup.initialComposition.slice(0, -selfQualifier.length) + `::${name}]]`;
    }
    writeFileSync5(startupFile, (0, import_yaml4.stringify)(startup));
    const deps = rows(repo, "deps");
    if (!deps.some((dep) => dep.name === "au-host-sdk")) repo.deps = [...deps, { name: "au-host-sdk" }];
    writeFileSync5(repoFile, (0, import_yaml4.stringify)(repo));
    writeFileSync5(workspaceFile, (0, import_yaml4.stringify)(workspace));
    for (const member of declared) if (member !== name && !located.has(member)) throw new Error(`Locate ${member} before creating this workspace.`);
    initGitRepo(staging, name);
    mkdirSync5(paths.engineConfig, { recursive: true });
    const repoBefore = existsSync3(reposFile) ? readFileSync6(reposFile) : void 0;
    const workspacesBefore = existsSync3(workspacesFile) ? readFileSync6(workspacesFile) : void 0;
    mkdirSync5(target);
    try {
      renameSync(staging, target);
      staging = void 0;
    } catch (error) {
      try {
        rmdirSync(target);
      } catch {
      }
      throw error;
    }
    try {
      writeFileSync5(reposFile, (0, import_yaml4.stringify)({ ...repos, repos: [...repoRows, { name, path: target }] }));
      writeFileSync5(workspacesFile, (0, import_yaml4.stringify)({ ...workspaces, workspaces: [...workspaceRows, { name, path: target }] }));
    } catch (error) {
      if (repoBefore) writeFileSync5(reposFile, repoBefore);
      else rmSync(reposFile, { force: true });
      if (workspacesBefore) writeFileSync5(workspacesFile, workspacesBefore);
      else rmSync(workspacesFile, { force: true });
      rmSync(target, { recursive: true, force: true });
      throw error;
    }
    return { ok: true, entryPath: target };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  } finally {
    if (staging) rmSync(staging, { recursive: true, force: true });
  }
}

// ../../arsumbris/au-host/app/src/main/workspace-edit.ts
var import_yaml5 = __toESM(require_dist());
import { existsSync as existsSync4, mkdirSync as mkdirSync6, readFileSync as readFileSync7, statSync as statSync5, writeFileSync as writeFileSync6 } from "node:fs";
import * as path7 from "node:path";
function findWorkspace(entry) {
  const repoPath = path7.join(entry, ".arsumbris", "repo.yaml");
  if (!existsSync4(repoPath)) {
    return { error: `${entry} is not a folder-repo (no .arsumbris/repo.yaml) \u2014 scaffold it before editing members` };
  }
  let entryName;
  try {
    const doc = (0, import_yaml5.parseDocument)(readFileSync7(repoPath, "utf8"));
    const n = doc.get("name");
    if (typeof n !== "string") return { error: `${repoPath} declares no name` };
    entryName = n;
  } catch (e) {
    return { error: `cannot read ${repoPath}: ${e.message}` };
  }
  return { entryName, wsPath: path7.join(entry, ".arsumbris", "workspace.yaml") };
}
function loadWorkspaceDoc(wsPath, entryName) {
  if (existsSync4(wsPath)) return (0, import_yaml5.parseDocument)(readFileSync7(wsPath, "utf8"));
  const doc = (0, import_yaml5.parseDocument)("");
  const edit = new import_yaml5.YAMLSeq();
  edit.add(entryName);
  doc.set("edit", edit);
  return doc;
}
function looksLikeRepo2(dir) {
  try {
    if (!statSync5(dir).isDirectory()) return false;
  } catch {
    return false;
  }
  return existsSync4(path7.join(dir, "package.json")) || existsSync4(path7.join(dir, "type")) || existsSync4(path7.join(dir, ".arsumbris"));
}
function ensureSeq(doc, key) {
  const node = doc.get(key);
  if (node instanceof import_yaml5.YAMLSeq) return node;
  const seq = new import_yaml5.YAMLSeq();
  doc.set(key, seq);
  return seq;
}
function stringItems(seq) {
  if (!(seq instanceof import_yaml5.YAMLSeq)) return [];
  return seq.items.map((it) => it instanceof import_yaml5.Scalar ? it.value : it).filter((v) => typeof v === "string");
}
function declaredNames(seq) {
  if (!(seq instanceof import_yaml5.YAMLSeq)) return [];
  return seq.items.map((it) => it instanceof import_yaml5.YAMLMap ? it.get("name") : void 0).filter((n) => typeof n === "string");
}
function removeString(seq, value) {
  if (!(seq instanceof import_yaml5.YAMLSeq)) return false;
  const idx = seq.items.findIndex((it) => (it instanceof import_yaml5.Scalar ? it.value : it) === value);
  if (idx < 0) return false;
  seq.delete(idx);
  return true;
}
var NAME_RE = /^[A-Za-z0-9._-]+$/;
function repoYamlPath(memberRoot) {
  return path7.join(memberRoot, ".arsumbris", "repo.yaml");
}
function scaffoldRegistry(memberRoot, memberName, description) {
  if (!NAME_RE.test(memberName)) return { ok: false, error: `invalid member name '${memberName}'` };
  const regPath = repoYamlPath(memberRoot);
  const doc = existsSync4(regPath) ? (0, import_yaml5.parseDocument)(readFileSync7(regPath, "utf8")) : (0, import_yaml5.parseDocument)("");
  if (typeof doc.get("name") === "string") return { ok: true };
  doc.set("name", memberName);
  if (description) doc.set("description", description);
  try {
    mkdirSync6(path7.dirname(regPath), { recursive: true });
    writeFileSync6(regPath, doc.toString());
  } catch (e) {
    return { ok: false, error: `write failed: ${e.message}` };
  }
  return { ok: true };
}
function addMember(entry, member) {
  const ws = findWorkspace(entry);
  if ("error" in ws) return { ok: false, error: ws.error };
  const { name, memberPath, description } = member;
  const role = member.role ?? "edit";
  if (!NAME_RE.test(name)) return { ok: false, error: `invalid member name '${name}'` };
  if (!existsSync4(memberPath)) return { ok: false, error: `path does not exist: ${memberPath}` };
  if (!looksLikeRepo2(memberPath)) return { ok: false, error: `${memberPath} is not a repo (no package.json / type/ / .arsumbris/)` };
  const doc = loadWorkspaceDoc(ws.wsPath, ws.entryName);
  const other = role === "edit" ? "discover" : "edit";
  const article = (r) => r === "edit" ? "an" : "a";
  if (stringItems(doc.get(role)).includes(name)) return { ok: false, error: `'${name}' is already ${article(role)} '${role}' member` };
  if (stringItems(doc.get(other)).includes(name)) {
    return { ok: false, error: `'${name}' is already ${article(other)} '${other}' member \u2014 a member has one role; remove it first` };
  }
  ensureSeq(doc, role).add(name);
  try {
    mkdirSync6(path7.dirname(ws.wsPath), { recursive: true });
    writeFileSync6(ws.wsPath, doc.toString());
  } catch (e) {
    return { ok: false, error: `write failed: ${e.message}` };
  }
  scaffoldRegistry(memberPath, name, description);
  return { ok: true };
}
function declarePeer(memberRoot, memberName, peerName, remote) {
  if (!NAME_RE.test(peerName)) return { ok: false, error: `invalid peer name '${peerName}'` };
  const regPath = repoYamlPath(memberRoot);
  const doc = existsSync4(regPath) ? (0, import_yaml5.parseDocument)(readFileSync7(regPath, "utf8")) : (0, import_yaml5.parseDocument)("");
  if (typeof doc.get("name") !== "string") doc.set("name", memberName);
  const deps = ensureSeq(doc, "deps");
  if (declaredNames(deps).includes(peerName)) return { ok: true };
  deps.add(doc.createNode(remote ? { name: peerName, remote } : { name: peerName }));
  try {
    mkdirSync6(path7.dirname(regPath), { recursive: true });
    writeFileSync6(regPath, doc.toString());
  } catch (e) {
    return { ok: false, error: `write failed: ${e.message}` };
  }
  return { ok: true };
}
function setMemberRole(entry, name, role) {
  const ws = findWorkspace(entry);
  if ("error" in ws) return { ok: false, error: ws.error };
  if (name === ws.entryName) {
    return { ok: false, error: `'${name}' is the entry repo \u2014 it must stay an 'edit' member` };
  }
  if (!existsSync4(ws.wsPath)) return { ok: false, error: `'${name}' is not a declared member (no workspace.yaml)` };
  const doc = (0, import_yaml5.parseDocument)(readFileSync7(ws.wsPath, "utf8"));
  const other = role === "edit" ? "discover" : "edit";
  if (stringItems(doc.get(role)).includes(name)) return { ok: true };
  const article = (r) => r === "edit" ? "an" : "a";
  if (!removeString(doc.get(other), name)) {
    return { ok: false, error: `'${name}' is not ${article(other)} '${other}' member` };
  }
  ensureSeq(doc, role).add(name);
  try {
    writeFileSync6(ws.wsPath, doc.toString());
  } catch (e) {
    return { ok: false, error: `write failed: ${e.message}` };
  }
  return { ok: true };
}
function setMemberDisabled(entry, name, disabled) {
  const ws = findWorkspace(entry);
  if ("error" in ws) return { ok: false, error: ws.error };
  if (name === ws.entryName) return { ok: false, error: `'${name}' is the entry repo \u2014 it cannot be disabled` };
  if (!existsSync4(ws.wsPath)) return { ok: false, error: `'${name}' is not a declared member (no workspace.yaml)` };
  const doc = (0, import_yaml5.parseDocument)(readFileSync7(ws.wsPath, "utf8"));
  const declared = stringItems(doc.get("edit")).includes(name) || stringItems(doc.get("discover")).includes(name);
  if (!declared) return { ok: false, error: `'${name}' is not a declared edit/discover member` };
  if (disabled) {
    const list = ensureSeq(doc, "disabled");
    if (stringItems(list).includes(name)) return { ok: true };
    list.add(name);
  } else {
    if (!removeString(doc.get("disabled"), name)) return { ok: true };
    const rest = doc.get("disabled");
    if (rest instanceof import_yaml5.YAMLSeq && rest.items.length === 0) doc.delete("disabled");
  }
  try {
    writeFileSync6(ws.wsPath, doc.toString());
  } catch (e) {
    return { ok: false, error: `write failed: ${e.message}` };
  }
  return { ok: true };
}
function removeMember(entry, name) {
  const ws = findWorkspace(entry);
  if ("error" in ws) return { ok: false, error: ws.error };
  if (name === ws.entryName) {
    return { ok: false, error: `'${name}' is the entry repo \u2014 a workspace.yaml must list its own repo in edit:` };
  }
  if (!existsSync4(ws.wsPath)) return { ok: false, error: `'${name}' is not a declared member (no workspace.yaml)` };
  const doc = (0, import_yaml5.parseDocument)(readFileSync7(ws.wsPath, "utf8"));
  const dropped = removeString(doc.get("edit"), name) || removeString(doc.get("discover"), name);
  if (!dropped) return { ok: false, error: `'${name}' is not a declared member` };
  try {
    writeFileSync6(ws.wsPath, doc.toString());
  } catch (e) {
    return { ok: false, error: `write failed: ${e.message}` };
  }
  return { ok: true };
}

// ../../arsumbris/au-host/app/src/main/terminal-preferences.ts
import * as fs6 from "node:fs";
import * as path8 from "node:path";
var terminalDefaults = {
  shell: "",
  prompt: "clean",
  scrollback: 1e4,
  cursorStyle: "bar",
  cursorBlink: true
};
var file = () => path8.join(hostConfigDir(), "terminal.json");
function validateTerminalPreferences(value) {
  if (!value || typeof value !== "object")
    throw Error("Terminal settings must be an object");
  const p = value;
  if (typeof p.shell !== "string" || p.shell.includes("\0"))
    throw Error("Invalid shell path");
  if (!["inherit", "raw", "minimal", "compact-git", "clean", "context"].includes(
    p.prompt
  ))
    throw Error("Invalid prompt preset");
  if (!Number.isInteger(p.scrollback) || p.scrollback < 0 || p.scrollback > 1e5)
    throw Error("Scrollback must be between 0 and 100000 lines");
  if (!["bar", "block", "underline"].includes(p.cursorStyle) || typeof p.cursorBlink !== "boolean")
    throw Error("Invalid cursor settings");
  return {
    shell: p.shell.trim(),
    prompt: p.prompt,
    scrollback: p.scrollback,
    cursorStyle: p.cursorStyle,
    cursorBlink: p.cursorBlink
  };
}
function readTerminalPreferences() {
  try {
    return validateTerminalPreferences(
      JSON.parse(fs6.readFileSync(file(), "utf8"))
    );
  } catch (error) {
    if (error.code === "ENOENT")
      return { ...terminalDefaults };
    throw error;
  }
}
function saveTerminalPreferences(value) {
  const next = validateTerminalPreferences(value);
  if (next.shell) {
    if (!path8.isAbsolute(next.shell))
      throw Error("Use an absolute shell executable path");
    fs6.accessSync(next.shell, fs6.constants.X_OK);
    if (!fs6.statSync(next.shell).isFile())
      throw Error("Shell must be an executable file");
  }
  fs6.mkdirSync(path8.dirname(file()), { recursive: true });
  const temp = file() + ".tmp";
  fs6.writeFileSync(temp, JSON.stringify(next, null, 2) + "\n", { mode: 384 });
  fs6.renameSync(temp, file());
  return next;
}

// ../../arsumbris/au-host/app/src/main/asset-response.ts
import { open, realpath } from "node:fs/promises";
import { dirname as dirname6, extname, isAbsolute as isAbsolute3, relative as relative2, resolve as resolve2, sep as sep2 } from "node:path";
async function artifactPath(entry, pathname) {
  if (pathname === "/" || pathname === "/index.html") return entry;
  try {
    const base = await realpath(dirname6(entry));
    const target = await realpath(resolve2(base, "." + decodeURIComponent(pathname)));
    const local = relative2(base, target);
    return local && local !== ".." && !local.startsWith(".." + sep2) && !isAbsolute3(local) ? target : null;
  } catch {
    return null;
  }
}

// ../../arsumbris/au-host/app/src/main/mcp.ts
import { spawn as spawn2 } from "node:child_process";
var DEFAULT_FORCE_AFTER_MS2 = 1500;
function lineSplitter2(onLine) {
  let rest = "";
  return (chunk) => {
    rest += chunk.toString("utf8");
    const lines = rest.split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) if (line.length > 0) onLine(line);
  };
}
var McpSupervisor = class {
  child = null;
  childWorkspace = null;
  listening = false;
  /** Assign to receive the child's log lines and its exit. */
  onLog = () => {
  };
  onExit = () => {
  };
  status(workspace) {
    const owned = this.childWorkspace === workspace && this.child !== null;
    return { running: owned, listening: owned && this.listening };
  }
  /**
   * Spawn the au-mcp daemon over the workspace as an owned child. Refuses when
   * this supervisor already owns one. Resolves once the spawn is confirmed (a
   * bad node/CLI path comes back as `{ ok: false, error }` synchronously via
   * node's `'error'` event); a daemon that starts then dies is surfaced via
   * `onExit`. The child is a long-running server, so we do NOT wait for exit.
   */
  async start(config) {
    const workspace = config.workspace;
    if (this.child && this.childWorkspace && this.childWorkspace !== workspace) {
      this.onLog(`switching workspace \u2014 stopping au-mcp for ${this.childWorkspace}`);
      await this.stop(this.childWorkspace);
    }
    if (this.child) {
      return { ok: false, error: "the host already owns a running au-mcp daemon" };
    }
    const args = [...config.nodeArgs, config.cliPath, "start", config.workspace];
    const child = spawn2(config.node, args, { cwd: workspace, env: process.env });
    const outcome = await new Promise((resolve3) => {
      const settle = (result) => {
        child.removeListener("spawn", onSpawn);
        child.removeListener("error", onError);
        child.removeListener("exit", onEarlyExit);
        resolve3(result);
      };
      const onSpawn = () => settle({ ok: true });
      const onError = (err) => settle({ ok: false, error: `failed to spawn au-mcp (${config.node}): ${err.message}` });
      const onEarlyExit = (code) => settle({ ok: false, error: `au-mcp exited before it started (code ${code})` });
      child.once("spawn", onSpawn);
      child.once("error", onError);
      child.once("exit", onEarlyExit);
    });
    if (!outcome.ok) return outcome;
    this.child = child;
    this.childWorkspace = workspace;
    this.listening = false;
    const onLine = (line) => {
      if (!this.listening && /listening on/i.test(line)) this.listening = true;
      this.onLog(line);
    };
    child.stdout.on("data", lineSplitter2(onLine));
    child.stderr.on("data", lineSplitter2(onLine));
    let exited = false;
    const notifyExit = (code) => {
      if (exited) return;
      exited = true;
      detachStdio(child);
      this.child = null;
      this.childWorkspace = null;
      this.listening = false;
      this.onExit(code);
    };
    child.on("error", (err) => {
      this.onLog(`au-mcp error: ${err.message}`);
      notifyExit(null);
    });
    child.on("exit", (code) => notifyExit(code));
    return { ok: true };
  }
  /**
   * Stop the owned au-mcp daemon with a graceful SIGTERM (its signal handler
   * stops the server and unlinks the socket), escalating to SIGKILL if it hangs.
   */
  async stop(workspace, forceAfterMs = DEFAULT_FORCE_AFTER_MS2) {
    const child = this.childWorkspace === workspace ? this.child : null;
    if (!child) return { ok: false, error: "the host does not own an au-mcp daemon for this workspace" };
    detachStdio(child);
    child.kill("SIGTERM");
    const exited = await waitForExit2(child, forceAfterMs);
    if (!exited) {
      this.onLog("au-mcp graceful shutdown timed out, sending SIGKILL");
      child.kill("SIGKILL");
    }
    return { ok: true };
  }
  /** Best-effort teardown of the owned child, for app quit. */
  dispose() {
    if (this.child) {
      detachStdio(this.child);
      this.child.kill("SIGTERM");
    }
  }
};
function detachStdio(child) {
  for (const stream of [child.stdout, child.stderr]) {
    try {
      stream.removeAllListeners("data");
      stream.pause();
    } catch {
    }
  }
}
function waitForExit2(child, ms) {
  if (child.exitCode !== null || child.signalCode !== null) return Promise.resolve(true);
  return new Promise((resolve3) => {
    const onExit = () => {
      clearTimeout(timer);
      resolve3(true);
    };
    const timer = setTimeout(() => {
      child.off("exit", onExit);
      resolve3(false);
    }, ms);
    child.once("exit", onExit);
  });
}

// ../../arsumbris/au-host/app/src/main/profiles.ts
import * as path9 from "node:path";
var import_yaml6 = __toESM(require_dist());
function profilesDir(entry) {
  return path9.join(entry, "operations", "agent-profile");
}
function profileFile(entry, name) {
  return path9.join(profilesDir(entry), `${name}.yaml`);
}
function safeName(name) {
  return name.trim().replace(/[/\\:]+/g, "-").replace(/\s+/g, " ").slice(0, 80).trim();
}
var HEADER = "# Agent-launch profile \u2014 a real `agent-profile` instance, engine-validated.\n# Values are TYPED REFS (skills: mcp.skill instance-refs, tools: mcp.tool def-refs, inject:\n# mcp.inject instance-refs); the host maps each to its runtime name at launch. Saved by au-host;\n# the launch picker reads it back.\n";
async function saveProfile(engine, entry, name, data) {
  const clean = safeName(name);
  if (!clean) return { ok: false, error: "a profile needs a name" };
  const doc = { type: "agent-profile::au-mcp-sdk" };
  if (data.skills !== void 0) doc.skills = data.skills;
  if (data.tools !== void 0) doc.tools = data.tools;
  if (data.inject !== void 0) doc.inject = data.inject;
  if (data.nativeToolAllowlist !== void 0) doc.nativeToolAllowlist = data.nativeToolAllowlist;
  if (data.hooks !== void 0) doc.hooks = data.hooks;
  if (data.hookConfig !== void 0) doc.hookConfig = data.hookConfig;
  if (data.adapter) {
    const discovered = await readSubtypes(await engine.wireReader(entry), "mcp.adapter");
    if (!("ready" in discovered) || !discovered.ready || !discovered.result)
      return { ok: false, error: "The workspace is not ready to resolve the selected adapter." };
    const matches = discovered.result.subtypes.filter((def) => def.name === data.adapter);
    const owners = [...new Set(matches.map((def) => def.repo))];
    if (owners.length !== 1 || !owners[0])
      return { ok: false, error: "The selected adapter does not have one discovered repository owner. Refresh adapters before saving." };
    doc.adapter = `[[${data.adapter}::${owners[0]}]]`;
  }
  const file2 = data.path ?? profileFile(entry, clean);
  const content = HEADER + (0, import_yaml6.stringify)(doc);
  const preview2 = await readPreviewMutation(await engine.wireReader(entry), {
    op: "write_file",
    path: file2,
    content
  });
  if ("ok" in preview2 || !preview2.ready)
    return { ok: false, error: "The workspace is not ready to validate this profile. Retry when the engine is ready." };
  if ("reject" in preview2.result)
    return { ok: false, error: preview2.result.reject.message };
  const target = preview2.result.target;
  const errors = target.diagnostics.filter((item) => item.severity === "error");
  if (errors.length)
    return { ok: false, error: errors.map((item) => item.message).join("\n") };
  if (!target.identities.some((identity) => identity.name === "agent-profile" && identity.repo === "au-mcp-sdk"))
    return { ok: false, error: "This location is not discoverable as a session profile. Check workspace scope and the profile type dependency before saving." };
  const current = await engine.readFile(entry, file2);
  const expectedHash = current.ok ? current.hash : void 0;
  const result = await engine.writeFile(entry, file2, content, expectedHash);
  if (!result.ok) {
    return {
      ok: false,
      error: result.conflict ? `"${clean}" changed on disk since it was read \u2014 reload before overwriting` : result.error ?? "profile write failed"
    };
  }
  return { ok: true, name: clean };
}
async function listProfiles(engine, entry) {
  const read = await engine.read(entry, { read: "instances_of", type: "agent-profile" });
  if (!read.ok || !read.ready) return [];
  const envelope = read.result;
  const matches = envelope?.instances_of;
  if (!Array.isArray(matches)) return [];
  const out = [];
  for (const match of matches) {
    if (typeof match.path !== "string") continue;
    const fields = match.fields ?? {};
    const refs = (value) => Array.isArray(value) ? value.filter((v) => typeof v === "string") : void 0;
    const adapterName = (value) => {
      if (typeof value !== "string") return void 0;
      const parsed = parseWikilink(value);
      return parsed.ok ? parsed.parts.target : void 0;
    };
    out.push({
      name: path9.basename(match.path).replace(/\.ya?ml$/, ""),
      path: match.path,
      adapter: adapterName(fields.adapter),
      skills: refs(fields.skills),
      tools: refs(fields.tools),
      inject: refs(fields.inject),
      nativeToolAllowlist: refs(fields.nativeToolAllowlist),
      // `hooks` is a def-ref list like `tools` — read back as the wikilink array.
      hooks: refs(fields.hooks),
      // `hookConfig` holds inline RECORD objects, not refs, so `refs()` (string-only) would drop
      // them. Read it back as the raw array the renderer re-stringifies into its config textarea.
      hookConfig: Array.isArray(fields.hookConfig) ? fields.hookConfig : void 0
    });
  }
  out.sort((a, b) => a.name.localeCompare(b.name));
  return out;
}
async function deleteProfile(engine, entry, name, filePath) {
  const file2 = filePath ?? profileFile(entry, safeName(name));
  const result = await engine.deleteFile(entry, file2);
  return result.ok ? { ok: true } : { ok: false, error: result.error ?? "profile delete failed" };
}

// ../../arsumbris/au-host/packages/type-query/src/index.ts
function refName(ref) {
  return parseTypeName(ref).name;
}

// ../../arsumbris/au-host/app/src/shared/package-root.ts
function packageRootOf(sourceFile) {
  const dir = sourceFile.slice(0, Math.max(0, sourceFile.lastIndexOf("/")));
  return dir.slice(0, Math.max(0, dir.lastIndexOf("/")));
}

// ../../arsumbris/au-host/app/src/main/adapter-discovery.ts
var BASE_TYPE = "mcp.adapter";
var RUNTIME_META = "adapter-runtime-meta";
var PRESENTATION_META = "adapter-presentation-meta";
function fieldValue(block, name) {
  return block.body.find((f) => f.name === name)?.value;
}
function toAdapter(def) {
  const runtime = def.meta_blocks?.find((b) => refName(b.type_name) === RUNTIME_META);
  const presentation = def.meta_blocks?.find((b) => refName(b.type_name) === PRESENTATION_META);
  if (!runtime || !presentation) return null;
  const launchEntry = fieldValue(runtime, "launchEntry");
  const skillsEntry = fieldValue(runtime, "skillsEntry");
  const injectEntry = fieldValue(runtime, "injectEntry");
  const contractVersion = fieldValue(runtime, "contractVersion");
  if (typeof launchEntry !== "string" || typeof skillsEntry !== "string" || typeof injectEntry !== "string" || typeof contractVersion !== "number") {
    return null;
  }
  const agentBinary = fieldValue(runtime, "agentBinary");
  const label = fieldValue(presentation, "label");
  const description = fieldValue(presentation, "description");
  return {
    name: def.name,
    dir: packageRootOf(def.source.file),
    runtime: {
      launchEntry,
      skillsEntry,
      injectEntry,
      contractVersion,
      ...typeof agentBinary === "string" ? { agentBinary } : {}
    },
    label: typeof label === "string" && label.length > 0 ? label : def.name,
    ...typeof description === "string" ? { description } : {}
  };
}
async function listAdapters(reader) {
  const result = await readSubtypes(reader, BASE_TYPE);
  if (!("ready" in result) || !result.ready || !result.result) return [];
  const out = [];
  for (const def of result.result.subtypes) {
    if (def.unmet_required_meta.length > 0) continue;
    const adapter = toAdapter(def);
    if (adapter) out.push(adapter);
  }
  out.sort((a, b) => a.name.localeCompare(b.name));
  return out;
}
async function selectAdapter(reader, name) {
  const adapters = await listAdapters(reader);
  if (name) {
    const found = adapters.find((a) => a.name === name);
    return found ? { ok: true, adapter: found } : { ok: false, error: `adapter '${name}' is not a discovered, launchable mcp.adapter in this workspace` };
  }
  if (adapters.length === 0) {
    return { ok: false, error: "no launchable mcp.adapter found in this workspace \u2014 none is mounted, or each is missing a required meta" };
  }
  if (adapters.length === 1) return { ok: true, adapter: adapters[0] };
  return {
    ok: false,
    error: `multiple adapters available (${adapters.map((a) => a.name).join(", ")}) \u2014 choose one`
  };
}

// ../../arsumbris/au-mcp-sdk/src/wire.ts
var MCP_CONTRACT_VERSION = 0;

// ../../arsumbris/au-mcp-sdk/src/client.ts
var DaemonConnectionError = class extends Error {
  code;
  constructor(code, message2) {
    super(message2);
    this.name = "DaemonConnectionError";
    this.code = code;
  }
};
var ContractVersionError = class extends Error {
  /** The version this SDK client speaks (`MCP_CONTRACT_VERSION`). */
  expected;
  /** The version the daemon reported. */
  actual;
  constructor(expected, actual) {
    super(
      `au-mcp wire contract mismatch: client speaks v${expected}, daemon is v${actual}. Run a matching daemon and client (siblings ship together).`
    );
    this.name = "ContractVersionError";
    this.expected = expected;
    this.actual = actual;
  }
};
var DEFAULT_REQUEST_TIMEOUT_MS = 3e4;
function createDaemonClient(transport, options = {}) {
  const timeoutMs = options.requestTimeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS;
  let nextId = 1;
  const pending = /* @__PURE__ */ new Map();
  const stopReceiving = transport.receive((response) => {
    const p = pending.get(response.id);
    if (!p) return;
    pending.delete(response.id);
    if (p.timer) clearTimeout(p.timer);
    p.onResponse(response);
  });
  transport.onClose?.((reason) => {
    const err = new DaemonConnectionError("connection-lost", reason?.message ?? "daemon connection dropped");
    for (const [id, p] of [...pending]) {
      pending.delete(id);
      if (p.timer) clearTimeout(p.timer);
      p.onFail(err);
    }
  });
  function request(build) {
    const id = nextId++;
    return new Promise((resolve3, reject) => {
      const timer = timeoutMs > 0 ? setTimeout(() => {
        pending.delete(id);
        reject(new DaemonConnectionError("timeout", `daemon did not respond within ${timeoutMs}ms`));
      }, timeoutMs) : void 0;
      pending.set(id, {
        onResponse: (response) => {
          if (response.kind === "error") reject(new Error(response.message));
          else resolve3(response);
        },
        onFail: reject,
        timer
      });
      try {
        transport.send(build(id));
      } catch (e) {
        pending.delete(id);
        if (timer) clearTimeout(timer);
        reject(e instanceof Error ? e : new Error(String(e)));
      }
    });
  }
  return {
    async sessionOpen(info) {
      const r = await request((id) => ({ kind: "session-open", id, info }));
      if (r.kind !== "opened") throw unexpected(r);
      if (r.contractVersion !== MCP_CONTRACT_VERSION) {
        throw new ContractVersionError(MCP_CONTRACT_VERSION, r.contractVersion);
      }
      return { contractVersion: r.contractVersion };
    },
    async sessionClose(session) {
      const r = await request((id) => ({ kind: "session-close", id, session }));
      if (r.kind !== "closed") throw unexpected(r);
    },
    async mediate(session, action) {
      const r = await request((id) => ({ kind: "mediate", id, session, action }));
      if (r.kind !== "decision") throw unexpected(r);
      return r.decision;
    },
    async observe(session, event) {
      const r = await request((id) => ({ kind: "observe", id, session, event }));
      if (r.kind !== "observed") throw unexpected(r);
      return r.text;
    },
    async invoke(session, tool, input) {
      const r = await request((id) => ({ kind: "invoke", id, session, tool, input }));
      if (r.kind !== "invoked") throw unexpected(r);
      return { result: r.result, isError: r.isError };
    },
    async turnEnd(session) {
      const r = await request((id) => ({ kind: "turn-end", id, session }));
      if (r.kind !== "turn-ended") throw unexpected(r);
    },
    async consultTrace(session, query) {
      const r = await request((id) => ({ kind: "consult-trace", id, session, query }));
      if (r.kind !== "trace") throw unexpected(r);
      return r.slice;
    },
    async listCapabilities(session, profile) {
      const r = await request((id) => ({ kind: "list-capabilities", id, session, profile }));
      if (r.kind !== "capabilities") throw unexpected(r);
      return { callables: r.callables, redirects: r.redirects };
    },
    async sessionGuards(session) {
      const r = await request((id) => ({ kind: "session-guards", id, session }));
      if (r.kind !== "guards") throw unexpected(r);
      return { denyNative: r.denyNative };
    },
    async sessionStartContext(session) {
      const r = await request((id) => ({ kind: "session-start-context", id, session }));
      if (r.kind !== "session-start-context") throw unexpected(r);
      return { inject: r.inject };
    },
    async ping() {
      const r = await request((id) => ({ kind: "ping", id }));
      if (r.kind !== "pong") throw unexpected(r);
      return { contractVersion: r.contractVersion, workspace: r.workspace };
    },
    async shutdown() {
      const r = await request((id) => ({ kind: "shutdown", id }));
      if (r.kind !== "shutdown-ack") throw unexpected(r);
    },
    async sessionRehydrate(session, events) {
      const r = await request((id) => ({ kind: "session-rehydrate", id, session, events }));
      if (r.kind !== "rehydrated") throw unexpected(r);
      return { injected: r.injected, refused: r.refused };
    },
    async listDormant() {
      const r = await request((id) => ({ kind: "list-dormant", id }));
      if (r.kind !== "dormant-sessions") throw unexpected(r);
      return r.sessions;
    },
    async retentionPreview(windowMs) {
      const r = await request((id) => ({ kind: "retention-preview", id, windowMs }));
      if (r.kind !== "retention-preview") throw unexpected(r);
      return r.sessions;
    },
    async retentionConfig() {
      const r = await request((id) => ({ kind: "retention-config", id }));
      if (r.kind !== "retention-config") throw unexpected(r);
      return { windowDays: r.windowDays, windowMs: r.windowMs };
    },
    async setRetentionWindow(windowDays) {
      const r = await request((id) => ({ kind: "set-retention-window", id, windowDays }));
      if (r.kind !== "retention-config") throw unexpected(r);
      return { windowDays: r.windowDays, windowMs: r.windowMs };
    },
    async retireSession(session) {
      const r = await request((id) => ({ kind: "retire-session", id, session }));
      if (r.kind !== "retired") throw unexpected(r);
      return { session: r.session };
    },
    dispose() {
      stopReceiving();
      for (const p of pending.values()) if (p.timer) clearTimeout(p.timer);
      pending.clear();
    }
  };
}
function unexpected(response) {
  return new Error(`unexpected daemon response: ${response.kind}`);
}

// ../../arsumbris/au-mcp-sdk/src/socket.ts
import { realpathSync as realpathSync3 } from "node:fs";
import { connect } from "node:net";
import { tmpdir as tmpdir2 } from "node:os";
import { join as join10 } from "node:path";

// ../../arsumbris/au-mcp-sdk/src/frame.ts
function encodeFrame2(message2) {
  const body = Buffer.from(JSON.stringify(message2), "utf8");
  const prefix = Buffer.alloc(4);
  prefix.writeUInt32BE(body.length, 0);
  return Buffer.concat([prefix, body]);
}
var MAX_FRAME_BYTES = 16 * 1024 * 1024;
var FrameTooLargeError2 = class extends Error {
  name = "FrameTooLargeError";
  length;
  max;
  // Explicit fields (not constructor parameter properties): parameter properties
  // are unsupported by Node's strip-only TS execution, which the hooks + CLI use.
  constructor(length, max) {
    super(`frame length ${length} exceeds maximum ${max}`);
    this.length = length;
    this.max = max;
  }
};
var FrameDecoder2 = class {
  chunks = [];
  buffered = 0;
  maxFrameBytes;
  constructor(maxFrameBytes = MAX_FRAME_BYTES) {
    this.maxFrameBytes = maxFrameBytes;
  }
  push(chunk) {
    if (chunk.length > 0) {
      this.chunks.push(chunk);
      this.buffered += chunk.length;
    }
    const values = [];
    while (this.buffered >= 4) {
      const length = this.readPrefix();
      if (length > this.maxFrameBytes) throw new FrameTooLargeError2(length, this.maxFrameBytes);
      if (this.buffered < 4 + length) break;
      const frame = this.take(4 + length);
      try {
        values.push(JSON.parse(frame.toString("utf8", 4)));
      } catch {
      }
    }
    return values;
  }
  /** The big-endian uint32 length prefix, reading across chunk boundaries. */
  readPrefix() {
    let value = 0;
    let read = 0;
    for (const chunk of this.chunks) {
      for (let i = 0; i < chunk.length && read < 4; i++, read++) {
        value = value * 256 + chunk[i];
      }
      if (read >= 4) break;
    }
    return value;
  }
  /** Consume exactly `n` bytes from the front, returning them as one Buffer. */
  take(n) {
    this.buffered -= n;
    const head = this.chunks[0];
    if (head.length >= n) {
      if (head.length === n) this.chunks.shift();
      else this.chunks[0] = head.subarray(n);
      return head.subarray(0, n);
    }
    const out = Buffer.allocUnsafe(n);
    let offset = 0;
    while (offset < n) {
      const chunk = this.chunks[0];
      const want = n - offset;
      if (chunk.length <= want) {
        chunk.copy(out, offset);
        offset += chunk.length;
        this.chunks.shift();
      } else {
        chunk.copy(out, offset, 0, want);
        this.chunks[0] = chunk.subarray(want);
        offset += want;
      }
    }
    return out;
  }
};

// ../../arsumbris/au-mcp-sdk/src/socket.ts
var U64_MASK2 = 0xffffffffffffffffn;
function fnv1a642(bytes) {
  let hash = 0xcbf29ce484222325n;
  for (const b of bytes) {
    hash ^= BigInt(b);
    hash = hash * 0x100000001b3n & U64_MASK2;
  }
  return hash;
}
function socketFileName2(entry) {
  const hash = fnv1a642(Buffer.from(entry, "utf8"));
  return `${hash.toString(16).padStart(16, "0")}.sock`;
}
function auDeviceDir2(owner, category) {
  const home = process.env.HOME ?? tmpdir2();
  return join10(home, ".arsumbris", owner, category);
}
function socketPath2(entry) {
  const canonical = realpathSync3(entry);
  return join10(auDeviceDir2("au-mcp", "run"), socketFileName2(canonical));
}
function connectSocket(socketPath3) {
  return new Promise((resolve3, reject) => {
    const socket = connect(socketPath3);
    const decoder = new FrameDecoder2();
    let onResponse = null;
    let onDrop = null;
    let dropped = false;
    const drop = (reason) => {
      if (dropped) return;
      dropped = true;
      onDrop?.(reason);
    };
    socket.on("data", (chunk) => {
      let frames;
      try {
        frames = decoder.push(chunk);
      } catch {
        socket.destroy();
        return;
      }
      for (const frame of frames) onResponse?.(frame);
    });
    socket.once("connect", () => {
      socket.off("error", reject);
      socket.on("error", (err) => drop(err));
      socket.on("close", () => drop());
      resolve3({
        send: (request) => {
          socket.write(encodeFrame2(request));
        },
        receive: (handler) => {
          onResponse = handler;
          return () => {
            onResponse = null;
          };
        },
        onClose: (handler) => {
          onDrop = handler;
        },
        close: () => socket.destroy()
      });
    });
    socket.once("error", reject);
  });
}

// ../../arsumbris/au-host/app/src/main/retention.ts
async function withClient(entry, fn) {
  const transport = await connectSocket(socketPath2(entry));
  const client = createDaemonClient(transport);
  try {
    return await fn(client);
  } finally {
    client.dispose();
    transport.close();
  }
}
function errMsg(err) {
  const message2 = err instanceof Error ? err.message : String(err);
  return `au-mcp daemon unreachable or failed: ${message2} \u2014 is the mcp daemon running for this workspace?`;
}
async function listDormant(entry) {
  try {
    const sessions = await withClient(entry, (c) => c.listDormant());
    return { ok: true, sessions };
  } catch (err) {
    return { ok: false, error: errMsg(err) };
  }
}
async function retentionPreview(entry, windowMs) {
  try {
    const sessions = await withClient(entry, (c) => c.retentionPreview(windowMs));
    return { ok: true, sessions };
  } catch (err) {
    return { ok: false, error: errMsg(err) };
  }
}
async function retentionConfig(entry) {
  try {
    const cfg = await withClient(entry, (c) => c.retentionConfig());
    return { ok: true, ...cfg };
  } catch (err) {
    return { ok: false, error: errMsg(err) };
  }
}
async function setRetentionWindow(entry, windowDays) {
  try {
    const cfg = await withClient(entry, (c) => c.setRetentionWindow(windowDays));
    return { ok: true, ...cfg };
  } catch (err) {
    return { ok: false, error: errMsg(err) };
  }
}
async function retireSession(entry, session) {
  try {
    const r = await withClient(entry, (c) => c.retireSession(session));
    return { ok: true, session: r.session };
  } catch (err) {
    return { ok: false, error: errMsg(err) };
  }
}

// ../../arsumbris/au-host/app/src/main/skills.ts
import { spawn as spawn3 } from "node:child_process";
import * as path10 from "node:path";
function run(adapter, extraArgs, onLog) {
  const { paths } = loadToolPaths();
  const entry = path10.join(adapter.dir, adapter.runtime.skillsEntry);
  const args = [...paths.nodeArgs, entry, ...extraArgs];
  return new Promise((resolve3) => {
    let out = "";
    let err = "";
    const child = spawn3(paths.node, args, { cwd: adapter.dir, env: process.env });
    child.on("error", (e) => resolve3({ spawnError: `failed to spawn gen-skills (${paths.node}): ${e.message}`, out: "", err: "", code: null }));
    child.stdout.on("data", (c) => {
      out += c.toString("utf8");
    });
    child.stderr.on("data", (c) => {
      const s = c.toString("utf8");
      err += s;
      if (onLog) {
        for (const line of s.split("\n")) if (line.trim().length > 0) onLog(`gen-skills: ${line}`);
      }
    });
    child.on("exit", (code) => resolve3({ out, err, code }));
  });
}
var EMPTY_MANIFEST = { skills: [], skipped: [] };
async function skillManifest(workspace, adapter, onLog) {
  const r = await run(adapter, ["--workspace", workspace, "--manifest"], onLog);
  if (r.spawnError || r.code !== 0) return EMPTY_MANIFEST;
  try {
    const parsed = JSON.parse(r.out.trim() || "{}");
    return { skills: parsed.skills ?? [], skipped: parsed.skipped ?? [] };
  } catch {
    return EMPTY_MANIFEST;
  }
}

// ../../arsumbris/au-host/app/src/main/inject.ts
import { spawn as spawn4 } from "node:child_process";
import * as path11 from "node:path";
function run2(adapter, extraArgs, onLog) {
  const { paths } = loadToolPaths();
  const entry = path11.join(adapter.dir, adapter.runtime.injectEntry);
  const args = [...paths.nodeArgs, entry, ...extraArgs];
  return new Promise((resolve3) => {
    let out = "";
    let err = "";
    const child = spawn4(paths.node, args, { cwd: adapter.dir, env: process.env });
    child.on("error", (e) => resolve3({ spawnError: `failed to spawn gen-inject (${paths.node}): ${e.message}`, out: "", err: "", code: null }));
    child.stdout.on("data", (c) => {
      out += c.toString("utf8");
    });
    child.stderr.on("data", (c) => {
      const s = c.toString("utf8");
      err += s;
      if (onLog) {
        for (const line of s.split("\n")) if (line.trim().length > 0) onLog(`gen-inject: ${line}`);
      }
    });
    child.on("exit", (code) => resolve3({ out, err, code }));
  });
}
var EMPTY_MANIFEST2 = { injects: [], skipped: [] };
async function injectManifest(workspace, adapter, onLog) {
  const r = await run2(adapter, ["--workspace", workspace, "--manifest"], onLog);
  if (r.spawnError || r.code !== 0) return EMPTY_MANIFEST2;
  try {
    const parsed = JSON.parse(r.out.trim() || "{}");
    return { injects: parsed.injects ?? [], skipped: parsed.skipped ?? [] };
  } catch {
    return EMPTY_MANIFEST2;
  }
}

// ../../arsumbris/au-host/app/src/main/agent-launch.ts
import { spawn as spawn5 } from "node:child_process";
import * as path12 from "node:path";
function selectFlag(name, values) {
  if (values === void 0) return [];
  return [name, values.join(",")];
}
async function launchAgent(workspace, opts, adapter, onLog) {
  if (opts.tools !== void 0 || opts.nativeTools !== void 0) {
    return { ok: false, error: "Inline tool selections are not supported. Save tool permissions in an agent profile and select that profile before launching." };
  }
  const { paths } = loadToolPaths();
  const agentBinary = adapter.runtime.agentBinary;
  if (!agentBinary) return { ok: false, error: `adapter '${adapter.name}' declares no agentBinary in its adapter-runtime-meta` };
  const binary = resolveAgentBinary(agentBinary);
  if (!binary) {
    return { ok: false, error: `agent binary '${agentBinary}' not found on PATH \u2014 set paths.yaml 'binaries.${agentBinary}' to its location` };
  }
  const entry = path12.join(adapter.dir, adapter.runtime.launchEntry);
  const args = [
    ...paths.nodeArgs,
    entry,
    "--workspace",
    workspace,
    "--binary",
    binary,
    ...selectFlag("--skills", opts.skills),
    ...selectFlag("--inject", opts.inject),
    ...opts.profile === void 0 ? [] : ["--profile", opts.profile],
    ...opts.resumeRef === void 0 ? [] : ["--resume", opts.resumeRef]
  ];
  return new Promise((resolve3) => {
    let out = "";
    let err = "";
    const child = spawn5(paths.node, args, { cwd: adapter.dir, env: process.env });
    child.on("error", (e) => resolve3({ ok: false, error: `failed to spawn launch (${paths.node}): ${e.message}` }));
    child.stdout.on("data", (c) => {
      out += c.toString("utf8");
    });
    child.stderr.on("data", (c) => {
      const s = c.toString("utf8");
      err += s;
      if (onLog) {
        for (const line of s.split("\n")) if (line.trim().length > 0) onLog(`launch: ${line}`);
      }
    });
    child.on("exit", (code) => {
      if (code !== 0) {
        resolve3({ ok: false, error: err.trim() || `launch exited with code ${code}` });
        return;
      }
      try {
        const parsed = JSON.parse(out.trim());
        resolve3({ ok: true, ...parsed });
      } catch {
        resolve3({ ok: false, error: `launch produced unparseable output: ${out.trim().slice(0, 200)}` });
      }
    });
  });
}

// ../../arsumbris/au-host/app/src/main/resume-selection.ts
function resumeSelection(sessions, id) {
  const session = sessions.find((s) => s.id === id);
  if (!session?.harness || !session.resumeRef) throw new Error("This session is no longer dormant or has no adapter resume recipe.");
  return { adapter: session.harness, options: { resumeRef: session.resumeRef, profile: session.profile } };
}
export {
  DaemonSupervisor2 as DaemonSupervisor,
  EngineConnections,
  McpSupervisor,
  ViewStateStore,
  addMember,
  artifactPath,
  createWorkspace,
  declarePeer,
  deleteProfile,
  discoverClosure,
  discoverWorkspaceTemplates,
  engineConfigDir,
  ensurePathsFile,
  hostConfigDir,
  injectManifest,
  inspectGate,
  launchAgent,
  listAdapters,
  listCompositions,
  listDormant,
  listProfiles,
  listWorkspaces,
  loadToolPaths,
  locateMembers,
  materializeWorkspace,
  missingLocations,
  readTerminalPreferences,
  removeMember,
  resumeSelection,
  retentionConfig,
  retentionPreview,
  retireSession,
  saveProfile,
  saveTerminalPreferences,
  saveToolPaths,
  scaffoldEntry,
  scaffoldRegistry,
  scanFor,
  selectAdapter,
  setMemberDisabled,
  setMemberRole,
  setRetentionWindow,
  skillManifest,
  touchComposition,
  touchWorkspace
};
