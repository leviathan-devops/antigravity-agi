// nofocus.c - LD_PRELOAD interposer for the compositor process (weston's x11 backend).
//
// PROBLEM (measured 2026-10-26 on a clean replica display, mutter 46.2 as the window
// manager, paired A/B on separate fresh displays):
//   libweston-13/x11-backend.so imports xcb_create_window / xcb_map_window and
//   references none of the _NET_WM_USER_TIME atoms. The host window manager therefore
//   sees a window with NO user-time at map and applies its default focus-on-map policy:
//   the compositor window takes focus AND the top of the stack.
//     A (no interposer): focus STOLEN, weston on TOP, _NET_WM_USER_TIME not found
//     B (this library) : focus KEPT,   _NET_WM_USER_TIME = 0
//   Every map is one focus theft, so every leaked or restarted compositor was one more.
//
// WHAT THIS DOES - two EWMH hints, set on the SAME connection immediately BEFORE the map
// request, which is the moment the window manager reads them:
//   _NET_WM_USER_TIME = 0     EWMH: a window whose user time is 0 must NOT be focused when
//                             it is mapped.
//   _NET_WM_STATE = [BELOW]   (only when NOFOCUS_BELOW=1) the window is placed UNDER the
//                             operator's windows from its first frame. The adapter releases
//                             it to the normal layer afterwards, so a human can still click
//                             it forward; it never starts on top.
//
//   WM_NORMAL_HINTS min = max = the window's created size (only when NOFOCUS_FIXED=1). MEASURED 2026-11-03: weston's x11
//                             window advertises min 128x128 / max 8192x8192, the operator's mutter MAXIMIZED it on a
//                             1920x1080 monitor (1920x1043 at 1704,37), libweston-13 resized its output to follow
//                             (weston_renderer_resize_output), Xwayland's root followed the output, and the instance's page
//                             geometry became the operator's monitor's (1920x987 instead of the calibrated 1626x875). A
//                             fixed-size window cannot be maximized or resized by any WM: the instance size is the size.
//
// Nothing else about the window changes. The compositor is otherwise untouched.
//
// NOFOCUS_TRACE=1 prints one line per map to stderr: "[nofocus] map win=0x.. user_time=0
// below=0|1". The adapter reads that line to learn the host window id EXACTLY, with no
// title heuristic, and refuses SHIM_NOT_LOADED when it is absent.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <xcb/xcb.h>

static xcb_atom_t intern(xcb_connection_t *c, const char *name)
{
    xcb_intern_atom_cookie_t ck = xcb_intern_atom(c, 0, (uint16_t)strlen(name), name);
    xcb_intern_atom_reply_t *r = xcb_intern_atom_reply(c, ck, NULL);
    xcb_atom_t a = 0;
    if (r) { a = r->atom; free(r); }
    return a;
}

xcb_void_cookie_t xcb_map_window(xcb_connection_t *c, xcb_window_t w)
{
    static xcb_void_cookie_t (*real)(xcb_connection_t *, xcb_window_t);
    static xcb_atom_t a_user_time, a_state, a_below;
    if (!real) {
        real = dlsym(RTLD_NEXT, "xcb_map_window");
        if (!real) {   /* fail LOUDLY: calling through NULL would crash the compositor with no cause */
            const char *why = dlerror();
            fprintf(stderr, "nofocus: dlsym(RTLD_NEXT, xcb_map_window) failed: %s\n", why ? why : "symbol absent");
            abort();
        }
    }

    if (!a_user_time) a_user_time = intern(c, "_NET_WM_USER_TIME");
    if (!a_state)     a_state     = intern(c, "_NET_WM_STATE");
    if (!a_below)     a_below     = intern(c, "_NET_WM_STATE_BELOW");

    /* A failed intern() (NULL reply, dead connection, unknown atom) used to skip the property write with no
     * diagnostic, while a failed dlsym aborts loudly: the window then mapped WITHOUT the no-focus hint,
     * which is exactly the focus theft this library exists to prevent, and nothing recorded it. The atom
     * stays 0 so the next map retries it; every skipped hint is reported on stderr. */
    uint32_t ut = 0;
    if (a_user_time) {
        xcb_change_property(c, XCB_PROP_MODE_REPLACE, w, a_user_time,
                            XCB_ATOM_CARDINAL, 32, 1, &ut);
    } else {
        fprintf(stderr, "nofocus: could not intern _NET_WM_USER_TIME: window 0x%x maps WITHOUT the no-focus hint\n", w);
    }

    const char *below = getenv("NOFOCUS_BELOW");
    int want_below = below && below[0] == '1';
    if (want_below) {
        if (a_state && a_below) {
            uint32_t st = a_below;
            xcb_change_property(c, XCB_PROP_MODE_REPLACE, w, a_state,
                                XCB_ATOM_ATOM, 32, 1, &st);
        } else {
            fprintf(stderr, "nofocus: could not intern _NET_WM_STATE/_NET_WM_STATE_BELOW: window 0x%x maps in the NORMAL layer\n", w);
        }
    }

    /* NOFOCUS_FIXED=1: pin the window to the size it was created with (ICCCM WM_SIZE_HINTS, 18 CARD32: flags, 4 obsolete,
     * min w/h, max w/h, inc w/h, min/max aspect (4), base w/h, gravity). A failed geometry read is reported and the hint
     * skipped - the map still happens (a missing size pin must not take the instance down), and the adapter's own read of
     * the hints after `up` refuses HOST_WINDOW_RESIZABLE. */
    const char *fixed = getenv("NOFOCUS_FIXED");
    int fw = 0, fh = 0;
    /* ONLY the host window: the process also maps windows on a SECOND connection - weston's own XWayland window manager mapping
     * frame windows inside Xwayland (measured: "map win=0x200028 ... fixed=1701x1027", a frame, not the host window). The host
     * window is the x11 backend's first map; its connection is remembered and only maps on it are pinned. */
    static xcb_connection_t *host_conn;
    if (!host_conn) host_conn = c;
    if (fixed && fixed[0] == '1' && c == host_conn) {
        xcb_get_geometry_reply_t *g = xcb_get_geometry_reply(c, xcb_get_geometry(c, w), NULL);
        if (g && g->width > 0 && g->height > 0) {
            fw = g->width; fh = g->height;
            uint32_t h[18] = {0};
            h[0] = (1u << 4) | (1u << 5);                  /* PMinSize | PMaxSize */
            h[5] = h[7] = (uint32_t)fw; h[6] = h[8] = (uint32_t)fh;
            xcb_change_property(c, XCB_PROP_MODE_REPLACE, w, XCB_ATOM_WM_NORMAL_HINTS, XCB_ATOM_WM_SIZE_HINTS, 32, 18, h);
        } else {
            fprintf(stderr, "nofocus: could not read the geometry of window 0x%x: its size is NOT pinned (a WM may resize it)\n", w);
        }
        free(g);
    }

    if (getenv("NOFOCUS_TRACE")) {
        char b[128];
        int n = snprintf(b, sizeof b, "[nofocus] map win=0x%x user_time=0 below=%d fixed=%dx%d\n",
                         w, want_below ? 1 : 0, fw, fh);
        /* snprintf returns the length the output WOULD have had: written unclamped, a truncated line read past
         * `b`, and a failure (n < 0) cast to size_t became a huge length */
        if (n > 0) (void)!write(2, b, (size_t)n < sizeof b ? (size_t)n : sizeof b - 1);
    }
    return real(c, w);
}
