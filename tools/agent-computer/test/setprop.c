#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <xcb/xcb.h>
/* setprop DISPLAY PROP TYPEATOM FORMAT hex-or-string */
int main(int argc, char **argv) {
  int scr = 0; xcb_connection_t *c = xcb_connect(argv[1], &scr);
  xcb_window_t root = xcb_setup_roots_iterator(xcb_get_setup(c)).data->root;
  xcb_atom_t p = xcb_intern_atom_reply(c, xcb_intern_atom(c, 0, strlen(argv[2]), argv[2]), 0)->atom;
  xcb_atom_t t = xcb_intern_atom_reply(c, xcb_intern_atom(c, 0, strlen(argv[3]), argv[3]), 0)->atom;
  int fmt = atoi(argv[4]);
  if (fmt == 8) xcb_change_property(c, XCB_PROP_MODE_REPLACE, root, p, t, 8, strlen(argv[5]), argv[5]);
  else { uint32_t v = strtoul(argv[5], 0, 0); xcb_change_property(c, XCB_PROP_MODE_REPLACE, root, p, t, 32, 1, &v); }
  xcb_flush(c); xcb_get_input_focus_reply(c, xcb_get_input_focus(c), 0); return 0; }
