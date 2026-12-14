#define _GNU_SOURCE
#include <Elementary.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static Evas_Object *pass_entry;
static int auth_ok = 0;

static void wipe(char *s) {
    if (!s) return;
    volatile char *p = (volatile char *)s;
    while (*p) *p++ = 0;
}

static void submit_cb(void *data, Evas_Object *obj, void *event) {
    (void)data; (void)obj; (void)event;
    const char *markup = elm_entry_entry_get(pass_entry);
    char *plain = markup ? elm_entry_markup_to_utf8(markup) : NULL;
    if (plain) {
        size_t len = strlen(plain);
        fwrite(plain, 1, len, stdout);
        fputc('\n', stdout);
        fflush(stdout);
        wipe(plain);
        free(plain);
        auth_ok = 1;
    }
    elm_exit();
}

static void cancel_cb(void *data, Evas_Object *obj, void *event) {
    (void)data; (void)obj; (void)event;
    auth_ok = 0;
    elm_exit();
}

static void key_down_cb(void *data, Evas *e, Evas_Object *obj, void *event) {
    (void)data; (void)e; (void)obj;
    Evas_Event_Key_Down *ev = event;
    if (ev && ev->key && !strcmp(ev->key, "Escape")) {
        auth_ok = 0;
        elm_exit();
    }
}

EAPI_MAIN int elm_main(int argc, char **argv) {
    const char *prompt = (argc > 1 && argv[1][0]) ? argv[1]
        : "Administrator authentication is required for Enaptic:";

    elm_policy_set(ELM_POLICY_QUIT, ELM_POLICY_QUIT_LAST_WINDOW_CLOSED);

    Evas_Object *win = elm_win_util_dialog_add(NULL, "enaptic-askpass", "Enaptic — Authentication");
    elm_win_autodel_set(win, EINA_TRUE);
    evas_object_smart_callback_add(win, "delete,request", cancel_cb, NULL);
    evas_object_event_callback_add(win, EVAS_CALLBACK_KEY_DOWN, key_down_cb, NULL);

    Evas_Object *pad = elm_frame_add(win);
    elm_object_style_set(pad, "pad_large");
    evas_object_size_hint_weight_set(pad, EVAS_HINT_EXPAND, EVAS_HINT_EXPAND);
    elm_win_resize_object_add(win, pad);
    evas_object_show(pad);

    Evas_Object *vbox = elm_box_add(win);
    elm_box_padding_set(vbox, 0, 10);
    evas_object_size_hint_weight_set(vbox, EVAS_HINT_EXPAND, EVAS_HINT_EXPAND);
    evas_object_size_hint_align_set(vbox, EVAS_HINT_FILL, EVAS_HINT_FILL);
    elm_object_content_set(pad, vbox);
    evas_object_show(vbox);

    Evas_Object *lbl = elm_label_add(win);
    elm_label_line_wrap_set(lbl, ELM_WRAP_WORD);
    elm_label_wrap_width_set(lbl, 380);
    char *esc = elm_entry_utf8_to_markup(prompt);
    elm_object_text_set(lbl, esc ? esc : prompt);
    free(esc);
    evas_object_size_hint_weight_set(lbl, EVAS_HINT_EXPAND, 0);
    evas_object_size_hint_align_set(lbl, EVAS_HINT_FILL, 0.5);
    elm_box_pack_end(vbox, lbl);
    evas_object_show(lbl);

    pass_entry = elm_entry_add(win);
    elm_entry_single_line_set(pass_entry, EINA_TRUE);
    elm_entry_password_set(pass_entry, EINA_TRUE);
    elm_entry_scrollable_set(pass_entry, EINA_TRUE);
    elm_object_part_text_set(pass_entry, "guide", "Password");
    evas_object_size_hint_weight_set(pass_entry, EVAS_HINT_EXPAND, 0);
    evas_object_size_hint_align_set(pass_entry, EVAS_HINT_FILL, 0.5);
    evas_object_smart_callback_add(pass_entry, "activated", submit_cb, NULL);
    elm_box_pack_end(vbox, pass_entry);
    evas_object_show(pass_entry);

    Evas_Object *hbox = elm_box_add(win);
    elm_box_horizontal_set(hbox, EINA_TRUE);
    elm_box_padding_set(hbox, 8, 0);
    evas_object_size_hint_weight_set(hbox, EVAS_HINT_EXPAND, 0);
    evas_object_size_hint_align_set(hbox, 1.0, 0.5);
    elm_box_pack_end(vbox, hbox);
    evas_object_show(hbox);

    Evas_Object *cancel = elm_button_add(win);
    elm_object_text_set(cancel, "Cancel");
    evas_object_smart_callback_add(cancel, "clicked", cancel_cb, NULL);
    elm_box_pack_end(hbox, cancel);
    evas_object_show(cancel);

    Evas_Object *ok = elm_button_add(win);
    elm_object_text_set(ok, "Authenticate");
    evas_object_smart_callback_add(ok, "clicked", submit_cb, NULL);
    elm_box_pack_end(hbox, ok);
    evas_object_show(ok);

    evas_object_resize(win, 420, 150);
    evas_object_show(win);
    elm_object_focus_set(pass_entry, EINA_TRUE);

    elm_run();
    return auth_ok ? 0 : 1;
}
ELM_MAIN()
