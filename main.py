
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('WebKit', '6.0')

from gi.repository import Gtk, Adw, Gio, WebKit, Gdk, Pango, GdkPixbuf, GLib
import feedparser
from bs4 import BeautifulSoup
import google.generativeai as genai
import ollama
import config
import json
import requests
import sys
import threading
from markdown_it import MarkdownIt

class RSSReaderWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.add_css_class("rss-reader-window")

        self.set_default_size(1200, 800)

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.box.add_css_class("main-box")
        self.set_content(self.box)

        self.header = Adw.HeaderBar()
        self.header.add_css_class("main-header")
        self.header.set_title_widget(Adw.WindowTitle.new("Newsly", ""))
        self.box.append(self.header)
        

        self.split_view = Adw.OverlaySplitView()
        self.split_view.add_css_class("main-split-view")
        self.split_view.set_vexpand(True)
        self.split_view.set_hexpand(True)
        self.box.append(self.split_view)

        self.article_placeholder_label = Gtk.Label(label="Select an article to read.")
        self.article_placeholder_label.set_halign(Gtk.Align.CENTER)
        self.article_placeholder_label.set_valign(Gtk.Align.CENTER)
        self.article_placeholder_label.set_css_classes(["dim-label", "article-placeholder-label"])

        self.summary_placeholder_label = Gtk.Label(label="Summary will appear here.")
        self.summary_placeholder_label.set_halign(Gtk.Align.CENTER)
        self.summary_placeholder_label.set_valign(Gtk.Align.CENTER)
        self.summary_placeholder_label.set_css_classes(["dim-label", "summary-placeholder-label"])

        self.load_preferences()
        self.create_ui()
        self.load_feeds()

    def open_in_browser(self, widget):
        if hasattr(self, 'current_article_url') and self.current_article_url:
            Gio.AppInfo.launch_default_for_uri(self.current_article_url)

    def on_toggle_feeds_button_clicked(self, button):
        self.split_view.set_show_sidebar(not self.split_view.get_show_sidebar())

    def on_toggle_settings_button_clicked(self, button):
        self.settings_revealer.set_reveal_child(not self.settings_revealer.get_reveal_child())

    def create_ui(self):
        # Feeds list (now a floating sidebar)
        self.feeds_list = Gtk.ListBox()
        self.feeds_list.add_css_class("feeds-list")
        self.feeds_list.connect("row-activated", self.on_feed_activated)
        self.feeds_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.feeds_list.set_vexpand(True)
        self.feeds_list.set_hexpand(True)

        self.feeds_scrolled_window = Gtk.ScrolledWindow()
        self.feeds_scrolled_window.add_css_class("feeds-scrolled-window")
        self.feeds_scrolled_window.set_child(self.feeds_list)
        self.feeds_scrolled_window.set_margin_bottom(10)
        self.feeds_scrolled_window.set_vexpand(True)
        self.feeds_scrolled_window.set_hexpand(True)
        self.feeds_scrolled_window.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.ALWAYS)

        self.feeds_panel_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, homogeneous=False)
        self.feeds_panel_box.add_css_class("feeds-panel-box")
        self.feeds_panel_box.set_vexpand(True)
        self.feeds_panel_box.set_hexpand(False)
        self.feeds_panel_box.set_halign(Gtk.Align.START)
        self.feeds_panel_box.set_size_request(250, -1)

        self.all_feeds_button = Gtk.Button.new_from_icon_name("view-list-symbolic")
        self.all_feeds_button.set_label("All Feeds")
        self.all_feeds_button.add_css_class("all-feeds-button")
        self.all_feeds_button.connect("clicked", self.load_all_feeds)
        self.feeds_panel_box.append(self.all_feeds_button)

        self.feeds_panel_box.append(self.feeds_scrolled_window)

        self.split_view.set_sidebar(self.feeds_panel_box)


        # Floating toolbar for article list
        self.article_list_toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.article_list_toolbar.set_halign(Gtk.Align.END)
        self.article_list_toolbar.set_valign(Gtk.Align.END)
        self.article_list_toolbar.set_margin_end(20)
        self.article_list_toolbar.set_margin_bottom(20)
        self.article_list_toolbar.add_css_class("floating-toolbar")
        self.article_list_toolbar.add_css_class("article-list-toolbar")

        self.group_articles_button = Gtk.Button.new_from_icon_name("view-list-bullet-symbolic")
        self.group_articles_button.set_label("Group Articles")
        self.group_articles_button.add_css_class("group-articles-button")
        self.group_articles_button.connect("clicked", self.group_articles)
        self.article_list_toolbar.append(self.group_articles_button)

        self.mark_all_read_button = Gtk.Button.new_from_icon_name("emblem-ok-symbolic")
        self.mark_all_read_button.set_label("Mark All as Read")
        self.mark_all_read_button.add_css_class("mark-all-read-button")
        self.mark_all_read_button.connect("clicked", self.mark_all_as_read)
        self.article_list_toolbar.append(self.mark_all_read_button)

        self.articles_overlay = Gtk.Overlay()
        self.articles_overlay.add_css_class("articles-overlay")

        self.articles_spinner = Gtk.Spinner()
        self.articles_spinner.set_size_request(50, 50)
        self.articles_spinner.set_halign(Gtk.Align.CENTER)
        self.articles_spinner.set_valign(Gtk.Align.CENTER)

        self.articles_notebook = Gtk.Notebook()
        self.articles_notebook.add_css_class("articles-notebook")
        self.articles_notebook.set_vexpand(True)
        self.articles_notebook.set_hexpand(True)

        self.unread_articles_list = Gtk.ListBox()
        self.unread_articles_list.add_css_class("unread-articles-list")
        self.unread_articles_list.connect("row-activated", self.on_article_activated)
        self.unread_articles_list.set_selection_mode(Gtk.SelectionMode.SINGLE)

        self.unread_articles_scrolled_window = Gtk.ScrolledWindow()
        self.unread_articles_scrolled_window.add_css_class("unread-articles-scrolled-window")
        self.unread_articles_scrolled_window.set_child(self.unread_articles_list)
        self.unread_articles_scrolled_window.set_vexpand(True)
        self.unread_articles_scrolled_window.set_hexpand(True)

        self.articles_notebook.append_page(self.unread_articles_scrolled_window, Gtk.Label(label="Unread"))

        self.read_articles_list = Gtk.ListBox()
        self.read_articles_list.add_css_class("read-articles-list")
        self.read_articles_list.connect("row-activated", self.on_article_activated)
        self.read_articles_list.set_selection_mode(Gtk.SelectionMode.SINGLE)

        self.read_articles_scrolled_window = Gtk.ScrolledWindow()
        self.read_articles_scrolled_window.add_css_class("read-articles-scrolled-window")
        self.read_articles_scrolled_window.set_child(self.read_articles_list)
        self.read_articles_scrolled_window.set_vexpand(True)
        self.read_articles_scrolled_window.set_hexpand(True)

        self.articles_notebook.append_page(self.read_articles_scrolled_window, Gtk.Label(label="Read"))

        self.articles_overlay.set_child(self.articles_notebook)
        self.articles_overlay.add_overlay(self.article_list_toolbar)
        self.articles_overlay.add_overlay(self.articles_spinner)

        # Content views (Article and Summary)
        self.article_view = WebKit.WebView()
        self.article_view.add_css_class("article-web-view")
        self.article_view.set_vexpand(True)
        self.article_view.set_hexpand(True)

        self.article_scrolled_window = Gtk.ScrolledWindow()
        self.article_scrolled_window.add_css_class("article-scrolled-window")
        self.article_scrolled_window.set_child(self.article_view)
        self.article_scrolled_window.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.ALWAYS)
        self.article_scrolled_window.set_margin_start(10)
        self.article_scrolled_window.set_margin_end(10)
        self.article_scrolled_window.set_margin_top(10)
        self.article_scrolled_window.set_margin_bottom(10)
        self.article_scrolled_window.set_vexpand(True)
        self.article_scrolled_window.set_hexpand(True)

        self.article_placeholder_label = Gtk.Label(label="Select an article to read.")
        self.article_placeholder_label.set_halign(Gtk.Align.CENTER)
        self.article_placeholder_label.set_valign(Gtk.Align.CENTER)
        self.article_placeholder_label.set_css_classes(["dim-label", "article-placeholder-label"])

        self.article_content_overlay = Gtk.Overlay()
        self.article_content_overlay.add_css_class("article-overlay")
        self.article_content_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.article_content_container.add_css_class("article-content-container")
        self.article_content_overlay.set_child(self.article_content_container)
        self.article_content_overlay.add_overlay(self.article_placeholder_label)

        # Replace Gtk.InfoBar with Gtk.Revealer
        self.short_article_revealer = Gtk.Revealer()
        self.short_article_revealer.add_css_class("short-article-revealer")
        self.short_article_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.short_article_revealer.set_reveal_child(False)

        self.short_article_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.short_article_box.set_css_classes(["info-bar", "info", "short-article-box"])
        self.short_article_box.set_halign(Gtk.Align.FILL)
        self.short_article_box.set_valign(Gtk.Align.START)
        self.short_article_box.set_margin_start(10)
        self.short_article_box.set_margin_end(10)
        self.short_article_box.set_margin_top(10)
        self.short_article_box.set_margin_bottom(10)

        self.short_article_label = Gtk.Label(label="This article seems short. A full version might be available on the web page.")
        self.short_article_label.add_css_class("short-article-label")
        self.short_article_label.set_hexpand(True)
        self.short_article_box.append(self.short_article_label)

        self.fetch_full_text_button = Gtk.Button(label="Fetch Full Text")
        self.fetch_full_text_button.add_css_class("fetch-full-text-button")
        self.fetch_full_text_button.connect("clicked", self.on_fetch_full_text_button_clicked)
        self.short_article_box.append(self.fetch_full_text_button)

        self.close_infobar_button = Gtk.Button.new_from_icon_name("window-close-symbolic")
        self.close_infobar_button.add_css_class("close-infobar-button")
        self.close_infobar_button.set_has_frame(False)
        self.close_infobar_button.connect("clicked", self.on_close_infobar_button_clicked)
        self.short_article_box.append(self.close_infobar_button)

        self.short_article_revealer.set_child(self.short_article_box)
        self.article_content_container.append(self.short_article_revealer)
        self.article_content_container.append(self.article_scrolled_window)

        self.summary_view = WebKit.WebView()
        self.summary_view.add_css_class("summary-web-view")
        self.summary_view.set_margin_start(10)
        self.summary_view.set_margin_end(10)
        self.summary_view.set_margin_top(10)
        self.summary_view.set_margin_bottom(10)
        self.summary_view.set_vexpand(True)
        self.summary_view.set_hexpand(True)

        self.summary_placeholder_label = Gtk.Label(label="Summary will appear here.")
        self.summary_placeholder_label.set_halign(Gtk.Align.CENTER)
        self.summary_placeholder_label.set_valign(Gtk.Align.CENTER)
        self.summary_placeholder_label.set_css_classes(["dim-label", "summary-placeholder-label"])

        self.summary_overlay = Gtk.Overlay()
        self.summary_overlay.add_css_class("summary-overlay")
        self.summary_overlay.set_child(self.summary_view)
        self.summary_overlay.add_overlay(self.summary_placeholder_label)

        self.reading_pane_notebook = Gtk.Notebook()
        self.reading_pane_notebook.add_css_class("reading-pane-notebook")
        article_tab_label = Gtk.Label(label="Article")
        article_tab_label.add_css_class("article-tab-label")
        self.reading_pane_notebook.append_page(self.article_content_overlay, article_tab_label)

        summary_tab_label = Gtk.Label(label="Summary")
        summary_tab_label.add_css_class("summary-tab-label")
        self.reading_pane_notebook.append_page(self.summary_overlay, summary_tab_label)

        self.web_view = WebKit.WebView()
        self.web_view.add_css_class("web-view-tab")
        self.web_view.set_margin_start(10)
        self.web_view.set_margin_end(10)
        self.web_view.set_margin_top(10)
        self.web_view.set_margin_bottom(10)
        self.web_view.set_vexpand(True)
        self.web_view.set_hexpand(True)
        web_view_tab_label = Gtk.Label(label="Web View")
        web_view_tab_label.add_css_class("web-view-tab-label")
        self.reading_pane_notebook.append_page(self.web_view, web_view_tab_label)

        article_placeholder_tab_label = Gtk.Label(label="Article")
        article_placeholder_tab_label.add_css_class("article-placeholder-tab-label")
        self.reading_pane_notebook.append_page(self.article_placeholder_label, article_placeholder_tab_label)
        self.summary_overlay.add_overlay(self.summary_placeholder_label)

        self.article_placeholder_label.hide()
        self.summary_placeholder_label.hide()
        self.article_scrolled_window.show()
        self.summary_view.show()
        self.reading_pane_notebook.connect("switch-page", self.on_reading_pane_page_switched)

        # Floating toolbar for content view
        self.content_toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.content_toolbar.set_halign(Gtk.Align.END)
        self.content_toolbar.set_valign(Gtk.Align.END)
        self.content_toolbar.set_margin_end(20)
        self.content_toolbar.set_margin_bottom(20)
        self.content_toolbar.add_css_class("floating-toolbar")
        self.content_toolbar.add_css_class("content-toolbar")

        self.open_browser_button = Gtk.Button(icon_name="web-browser-symbolic")
        self.open_browser_button.add_css_class("open-browser-button")
        self.open_browser_button.connect("clicked", self.open_in_browser)
        self.open_browser_button.set_sensitive(False) # Disabled until an article is selected
        self.content_toolbar.append(self.open_browser_button)

        self.summarize_button = Gtk.Button(label="✨ Summarize")
        self.summarize_button.add_css_class("summarize-button")
        self.summarize_button.connect("clicked", self.on_summarize_button_clicked)
        self.summarize_button.set_sensitive(False) # Disabled until an article is selected
        self.content_toolbar.append(self.summarize_button)

        self.regenerate_summary_button = Gtk.Button(icon_name="view-refresh-symbolic")
        self.regenerate_summary_button.add_css_class("regenerate-summary-button")
        self.regenerate_summary_button.connect("clicked", self.on_regenerate_summary_button_clicked)
        self.regenerate_summary_button.set_sensitive(False) # Disabled until an article is selected
        self.content_toolbar.append(self.regenerate_summary_button)

        self.settings_menu_button = Gtk.Button(icon_name="preferences-system-symbolic")
        self.settings_menu_button.add_css_class("settings-menu-button")
        self.settings_menu_button.connect("clicked", self.on_toggle_settings_button_clicked)
        self.header.pack_end(self.settings_menu_button)

        # Settings sidebar
        self.settings_revealer = Gtk.Revealer()
        self.settings_revealer.add_css_class("settings-revealer")
        self.settings_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_LEFT)
        self.settings_revealer.set_reveal_child(False)

        self.settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.settings_box.add_css_class("settings-box")
        self.settings_box.set_size_request(300, -1)
        self.settings_box.set_halign(Gtk.Align.END)
        self.settings_box.set_valign(Gtk.Align.FILL)
        self.settings_box.set_margin_start(10)
        self.settings_box.set_margin_end(10)
        self.settings_box.set_margin_top(10)
        self.settings_box.set_margin_bottom(10)

        # Move AI settings to the new sidebar
        ai_settings_label = Gtk.Label(label="AI Settings", xalign=0)
        ai_settings_label.add_css_class("settings-section-label")
        self.settings_box.append(ai_settings_label)

        self.ai_service_combo = Gtk.ComboBoxText()
        self.ai_service_combo.add_css_class("ai-service-combo")
        self.ai_service_combo.append_text("Gemini")
        self.ai_service_combo.append_text("Ollama")
        if self.preferences["ai_service"] == "Gemini":
            self.ai_service_combo.set_active(0)
        elif self.preferences["ai_service"] == "Ollama":
            self.ai_service_combo.set_active(1)
        self.ai_service_combo.connect("changed", self.on_ai_service_changed)
        self.settings_box.append(self.ai_service_combo)

        gemini_model_label = Gtk.Label(label="Gemini Model:", xalign=0)
        gemini_model_label.add_css_class("gemini-model-label")
        self.settings_box.append(gemini_model_label)
        self.gemini_model_combo = Gtk.ComboBoxText()
        self.gemini_model_combo.add_css_class("gemini-model-combo")
        self.gemini_model_combo.connect("changed", self.on_gemini_model_changed)
        self.settings_box.append(self.gemini_model_combo)

        ollama_model_label = Gtk.Label(label="Ollama Model:", xalign=0)
        ollama_model_label.add_css_class("ollama-model-label")
        self.settings_box.append(ollama_model_label)
        self.ollama_model_combo = Gtk.ComboBoxText()
        self.ollama_model_combo.add_css_class("ollama-model-combo")
        self.ollama_model_combo.connect("changed", self.on_ollama_model_changed)
        self.settings_box.append(self.ollama_model_combo)

        if self.preferences["ai_service"] == "Gemini":
            self.gemini_model_combo.show()
            self.ollama_model_combo.hide()
        elif self.preferences["ai_service"] == "Ollama":
            self.gemini_model_combo.hide()
            self.ollama_model_combo.show()
        else:
            self.gemini_model_combo.hide()
            self.ollama_model_combo.hide()

        self.settings_revealer.set_child(self.settings_box)

        self.content_overlay = Gtk.Overlay()
        self.content_overlay.add_css_class("content-overlay")
        self.content_overlay.set_child(self.reading_pane_notebook)
        self.content_overlay.add_overlay(self.content_toolbar)
        self.content_overlay.add_overlay(self.settings_revealer) # Add settings_revealer here
        self.content_overlay.set_vexpand(True)
        self.content_overlay.set_hexpand(True)

        self.leaflet = Adw.Leaflet()
        self.leaflet.add_css_class("articles-content-leaflet")
        self.leaflet.set_vexpand(True)
        self.leaflet.set_hexpand(True)
        self.leaflet.append(self.articles_overlay)
        self.leaflet.append(self.content_overlay)

        self.split_view.set_content(self.leaflet)

        # Buttons
        self.toggle_feeds_button = Gtk.Button(icon_name="sidebar-show-symbolic")
        self.toggle_feeds_button.add_css_class("toggle-feeds-button")
        self.toggle_feeds_button.connect("clicked", self.on_toggle_feeds_button_clicked)
        self.header.pack_start(self.toggle_feeds_button)

        self.add_menu_button = Gtk.MenuButton(icon_name="list-add-symbolic")
        self.add_menu_button.add_css_class("add-menu-button")
        self.header.pack_start(self.add_menu_button)

        # Create a popover for the add/remove/import buttons
        self.add_remove_popover = Gtk.Popover()
        self.add_remove_popover.add_css_class("add-remove-popover")
        popover_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        popover_box.add_css_class("add-remove-popover-box")
        popover_box.set_spacing(5)
        self.add_remove_popover.set_child(popover_box)

        self.add_button = Gtk.Button(label="Add Feed")
        self.add_button.add_css_class("add-feed-button")
        self.add_button.connect("clicked", self.add_feed)
        popover_box.append(self.add_button)

        self.remove_button = Gtk.Button(label="Remove Feed")
        self.remove_button.add_css_class("remove-feed-button")
        self.remove_button.connect("clicked", self.remove_feed)
        popover_box.append(self.remove_button)

        self.import_button = Gtk.Button(label="Import OPML")
        self.import_button.add_css_class("import-opml-button")
        self.import_button.connect("clicked", self.import_opml)
        popover_box.append(self.import_button)

        self.add_menu_button.set_popover(self.add_remove_popover)

        self.refresh_feeds_button = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        self.refresh_feeds_button.add_css_class("refresh-feeds-button")
        self.refresh_feeds_button.connect("clicked", self.refresh_all_feeds)
        self.header.pack_start(self.refresh_feeds_button)

        self.populate_gemini_models()
        self.populate_ollama_models()

    def populate_gemini_models(self):
        try:
            genai.configure(api_key=config.GEMINI_API_KEY)
            print("Populating Gemini models...")
            available_models = []
            for model in genai.list_models():
                if 'generateContent' in model.supported_generation_methods:
                    self.gemini_model_combo.append_text(model.name)
                    available_models.append(model.name)
            print(f"Available Gemini models appended: {available_models}")

            # Set active model from preferences
            preferred_model = self.preferences.get("gemini_model")
            print(f"Preferred Gemini model from preferences: {preferred_model}")
            if preferred_model and preferred_model in available_models:
                self.gemini_model_combo.set_active_id(preferred_model)
                print(f"Set active Gemini model to: {preferred_model}")
            else:
                self.gemini_model_combo.set_active(0)
                print("No preferred model found or available, setting to first model.")
        except Exception as e:
            print(f"Error listing Gemini models: {e}")

    def populate_ollama_models(self):
        try:
            print("Populating Ollama models...")
            available_models = []
            for model in ollama.list()['models']:
                self.ollama_model_combo.append_text(model.model)
                available_models.append(model.model)
            print(f"Available Ollama models appended: {available_models}")

            # Set active model from preferences
            preferred_model = self.preferences.get("ollama_model")
            print(f"Preferred Ollama model from preferences: {preferred_model}")
            if preferred_model and preferred_model in available_models:
                self.ollama_model_combo.set_active_id(preferred_model)
                print(f"Set active Ollama model to: {preferred_model}")
            else:
                self.ollama_model_combo.set_active(0)
                print("No preferred Ollama model found or available, setting to first model.")
        except Exception as e:
            print(f"Error listing Ollama models: {e}")

    def on_ai_service_changed(self, combo):
        text = combo.get_active_text()
        print(f"AI Service changed to: {text}")
        self.preferences["ai_service"] = text
        self.save_preferences()
        if text == "Gemini":
            self.gemini_model_combo.show()
            self.ollama_model_combo.hide()
        elif text == "Ollama":
            self.gemini_model_combo.hide()
            self.ollama_model_combo.show()
        else:
            self.gemini_model_combo.hide()
            self.ollama_model_combo.hide()

    def on_gemini_model_changed(self, combo):
        model_name = combo.get_active_text()
        print(f"Gemini Model changed to: {model_name}")
        self.preferences["gemini_model"] = model_name
        self.save_preferences()

    def on_ollama_model_changed(self, combo):
        model_name = combo.get_active_text()
        print(f"Ollama Model changed to: {model_name}")
        self.preferences["ollama_model"] = model_name
        self.save_preferences()

    def load_feeds(self):
        try:
            with open("feeds.json", "r") as f:
                self.feeds = json.load(f)
            # Ensure each feed has an 'articles' list
            for feed in self.feeds:
                if "articles" not in feed:
                    feed["articles"] = []
        except (FileNotFoundError, json.JSONDecodeError):
            self.feeds = []

        self.update_feeds_list()

    def save_feeds(self):
        with open("feeds.json", "w") as f:
            json.dump(self.feeds, f)

    def load_preferences(self):
        try:
            with open("preferences.json", "r") as f:
                self.preferences = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.preferences = {"ai_service": "Gemini", "gemini_model": None}

    def save_preferences(self):
        with open("preferences.json", "w") as f:
            json.dump(self.preferences, f)

    def _load_favicon_async(self, favicon_image, favicon_url):
        try:
            response = requests.get(favicon_url, stream=True, timeout=5)
            if response.status_code == 200:
                pixbuf_loader = GdkPixbuf.PixbufLoader.new()
                pixbuf_loader.write(response.content)
                pixbuf_loader.close()
                pixbuf = pixbuf_loader.get_pixbuf()
                if pixbuf:
                    scaled_pixbuf = pixbuf.scale_simple(16, 16, GdkPixbuf.InterpType.BILINEAR)
                    GLib.idle_add(favicon_image.set_from_pixbuf, scaled_pixbuf)
        except Exception as e:
            print(f"Error loading favicon: {e}")

    def update_feeds_list(self):
        while True:
            row = self.feeds_list.get_row_at_index(0)
            if not row:
                break
            self.feeds_list.remove(row)

        for feed in self.feeds:
            row = Gtk.ListBoxRow()
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.set_child(hbox)

            favicon_image = Gtk.Image()
            hbox.append(favicon_image)

            if feed.get("favicon_url"):
                threading.Thread(target=self._load_favicon_async, args=(favicon_image, feed["favicon_url"])).start()

            label = Gtk.Label(label=feed["title"], xalign=0)
            label.set_wrap(True)
            label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_hexpand(True)
            hbox.append(label)

            hbox.add_css_class("feed-item")

            row.feed_url = feed["url"]
            self.feeds_list.append(row)

        

    def get_favicon_url(self, url):
        try:
            response = requests.get(url, timeout=5)
            soup = BeautifulSoup(response.text, 'html.parser')
            # Try to find favicon link in HTML
            for link in soup.find_all('link', rel=['icon', 'shortcut icon', 'apple-touch-icon']):
                if link.get('href'):
                    return link.get('href')
            # Fallback to /favicon.ico
            return f"{url.split('/')[0]}//{(url.split('/')[2])}/favicon.ico"
        except Exception as e:
            print(f"Error fetching favicon for {url}: {e}")
            return None

    def add_feed(self, widget):
        dialog = Adw.InputDialog(title="Add Feed", parent=self)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Add", Gtk.ResponseType.ACCEPT)

        entry = Gtk.Entry()
        dialog.set_content(entry)

        def on_response(dialog, response):
            if response == Gtk.ResponseType.ACCEPT:
                url = entry.get_text()
                if not url:
                    return

                feed = feedparser.parse(url)
                favicon_url = self.get_favicon_url(url)
                self.feeds.append({"title": feed.feed.title, "url": url, "articles": [], "favicon_url": favicon_url})
                self.save_feeds()
                self.update_feeds_list()
                self.add_remove_popover.popdown()

        dialog.connect("response", on_response)
        dialog.present()

    def remove_feed(self, widget):
        selected_row = self.feeds_list.get_selected_row()
        if not selected_row:
            return

        feed_url = selected_row.feed_url
        self.feeds = [feed for feed in self.feeds if feed["url"] != feed_url]
        self.save_feeds()
        self.update_feeds_list()
        self.add_remove_popover.popdown()

    def import_opml(self, widget):
        self.file_chooser_dialog = Gtk.FileChooserNative.new(
            title="Please choose an OPML file",
            parent=self,
            action=Gtk.FileChooserAction.OPEN,
        )

        def on_response(dialog, response):
            if response == Gtk.ResponseType.ACCEPT:
                filename = dialog.get_file().get_path()
                try:
                    with open(filename, 'r', encoding='utf-8') as f:
                        soup = BeautifulSoup(f, 'xml')

                    for outline in soup.find_all('outline', type='rss'):
                        title = outline.get('title') or outline.get('text')
                        url = outline.get('xmlUrl')
                        if title and url:
                            favicon_url = self.get_favicon_url(url)
                            self.feeds.append({"title": title, "url": url, "favicon_url": favicon_url})
                    self.save_feeds()
                    self.update_feeds_list()
                except Exception as e:
                    print(f"Error parsing or processing OPML file: {e}")
            self.add_remove_popover.popdown()
            self.file_chooser_dialog = None

        self.file_chooser_dialog.connect("response", on_response)
        self.file_chooser_dialog.show()

    def on_feed_activated(self, widget, row):
        feed_url = row.feed_url
        selected_feed_index = -1
        for i, feed_data in enumerate(self.feeds):
            if feed_data["url"] == feed_url:
                selected_feed_index = i
                break

        if selected_feed_index == -1:
            return

        feed = feedparser.parse(feed_url)

        # Add new articles to the stored feed
        if "articles" not in self.feeds[selected_feed_index]:
            self.feeds[selected_feed_index]["articles"] = []
        for entry in feed.entries:
            # Use entry.link as a unique identifier
            if not any(article["link"] == entry.link for article in self.feeds[selected_feed_index]["articles"]):
                self.feeds[selected_feed_index]["articles"].append({
                    "title": entry.title,
                    "link": entry.link,
                    "content": entry.content[0].value if hasattr(entry, 'content') else entry.summary,
                    "read": False,
                    "summary": None
                })
        self.save_feeds()

        self.update_articles_list(self.feeds[selected_feed_index]["articles"])

    def on_article_activated(self, widget, row):
        print(f"Article activated: {row.article_data['title']}")
        article = row.article_data
        article["read"] = True
        self.save_feeds()
        self.update_articles_list(self.get_all_articles())

        self.article_placeholder_label.hide()
        self.summary_placeholder_label.hide()
        self.article_scrolled_window.show()
        self.summary_view.show()

        self.current_article_url = article["link"]
        self.open_browser_button.set_sensitive(True)
        self.summarize_button.set_sensitive(True)
        self.regenerate_summary_button.set_sensitive(True)

        content = article['content']
        soup = BeautifulSoup(content, 'html.parser')

        style_tag = soup.new_tag("style")
        style_tag.string = """
html, body {
    width: 100%;
    word-wrap: break-word;
    white-space: normal;
}
img,
video,
audio {
    max-width: 100%;
    height: auto;
}
"""

        head_tag = soup.find('head')
        if not head_tag:
            head_tag = soup.new_tag('head')
            if soup.html:
                soup.html.insert(0, head_tag)
            else:
                soup.insert(0, head_tag)

        head_tag.append(style_tag)

        modified_content = str(soup)
        self.article_view.load_html(modified_content, None)
        self.web_view.load_uri(article['link'])

        # Check article length and show infobar if short
        soup = BeautifulSoup(content, 'html.parser')
        text = soup.get_text()
        word_count = len(text.split())

        if word_count < 50:
            self.short_article_revealer.set_reveal_child(True)
        else:
            self.short_article_revealer.set_reveal_child(False)

        if article.get("summary"):
            self.summary_view.load_html(MarkdownIt().render(article["summary"]), None)
        else:
            self.summary_view.load_html("", None) # Clear previous summary

    def on_fetch_full_text_button_clicked(self, widget):
        selected_row = self.articles_list.get_selected_row()
        if selected_row:
            article = selected_row.article_data
            url = article["link"]
            try:
                response = requests.get(url, timeout=10)
                soup = BeautifulSoup(response.text, 'html.parser')
                # Attempt to find the main content of the article
                # This is a very basic attempt and might need more sophisticated logic
                # depending on the website structures.
                main_content = soup.find('article') or soup.find('main') or soup.find('body')
                if main_content:
                    full_text = main_content.get_text(separator='\n')
                    self.article_view.load_html(f"<h1>Full Text from Webpage</h1><pre>{full_text}</pre>", None)
                    self.short_article_revealer.set_reveal_child(False)
                else:
                    print("Could not find main content on the webpage.")
            except Exception as e:
                print(f"Error fetching full text: {e}")

    def on_close_infobar_button_clicked(self, widget):
        self.short_article_revealer.set_reveal_child(False)

    def on_reading_pane_page_switched(self, notebook, page, page_num):
        if page_num == 1: # Summary tab
            selected_row = self.articles_list.get_selected_row()
            if selected_row and hasattr(selected_row, 'article_data'):
                article = selected_row.article_data
                print(f"Article data in on_reading_pane_page_switched: {article}")
                if not article.get("summary"):
                    # Display loading spinner
                    spinner = Gtk.Spinner()
                    spinner.set_size_request(50, 50)
                    spinner.start()
                    spinner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                    spinner_box.set_halign(Gtk.Align.CENTER)
                    spinner_box.set_valign(Gtk.Align.CENTER)
                    spinner_box.append(spinner)
                    self.summary_overlay.add_overlay(spinner_box) # Show spinner
                    self.current_spinner_box = spinner_box # Store reference to spinner box
                    spinner.start()
                    print("About to call summarize_article.")
                    self.summarize_article(article)

    def summarize_article(self, article):
        print("Starting summarization...")
        content = article['content']

        soup = BeautifulSoup(content, 'html.parser')
        text = soup.get_text()
        print(f"Text extracted for summarization (first 200 chars): {text[:200]}")

        with open('summarize_prompt.txt', 'r') as file:
            prompt = file.read()
        print(f"Summarization prompt: {prompt}")

        service = self.ai_service_combo.get_active_text()
        print(f"AI service selected: {service}")

        summary = ""
        if service == "Gemini":
            try:
                genai.configure(api_key=config.GEMINI_API_KEY)
                model_name = self.preferences["gemini_model"]
                print(f"Gemini model selected: {model_name}")
                model = genai.GenerativeModel(model_name)
                response = model.generate_content(f"{prompt} --- Summarize the following text: {text}")
                summary = response.text
                print(f"Gemini raw response: {response}")
                print(f"Gemini summary text (first 200 chars): {summary[:200]}")
            except Exception as e:
                summary = f"Error with Gemini: {e}"
                print(f"Gemini error: {e}")
        elif service == "Ollama":
            try:
                model_name = self.preferences["ollama_model"]
                print(f"Ollama model selected: {model_name}")
                response = ollama.chat(model=model_name, messages=[
                    {
                        'role': 'user',
                        'content': f"{prompt} --- Summarize the following text: {text}",
                    },
                ])
                summary = response['message']['content']
                print(f"Ollama raw response: {response}")
                print(f"Ollama summary text (first 200 chars): {summary[:200]}")
            except Exception as e:
                summary = f"Error with Ollama: {e}"
                print(f"Ollama error: {e}")

        article["summary"] = summary
        self.save_feeds()

        html_summary = MarkdownIt().render(summary)
        if hasattr(self, 'current_spinner_box') and self.current_spinner_box:
            self.summary_overlay.remove_overlay(self.current_spinner_box) # Remove spinner
            self.current_spinner_box = None
        self.summary_view.load_html(html_summary, None)
        print("Summarization complete.")

    def on_summarize_button_clicked(self, widget):
        self.reading_pane_notebook.set_current_page(1) # Switch to Summary tab

    def on_regenerate_summary_button_clicked(self, widget):
        selected_row = self.articles_list.get_selected_row()
        if selected_row:
            article = selected_row.article_data
            article["summary"] = None # Clear existing summary
            self.save_feeds()
            self.reading_pane_notebook.set_current_page(1) # Switch to Summary tab to trigger regeneration

    def update_articles_list(self, articles):
        while True:
            row = self.unread_articles_list.get_row_at_index(0)
            if not row:
                break
            self.unread_articles_list.remove(row)

        while True:
            row = self.read_articles_list.get_row_at_index(0)
            if not row:
                break
            self.read_articles_list.remove(row)

        for article in articles:
            article_row = Gtk.ListBoxRow()
            article_row.add_css_class("article-list-row")
            article_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            article_box.add_css_class("article-list-box")

            title_label = Gtk.Label(label=article["title"], xalign=0)
            title_label.set_wrap(True)
            title_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            title_label.set_ellipsize(Pango.EllipsizeMode.END)
            title_label.set_hexpand(True)
            title_label.set_css_classes(["title-label"])

            # Extract plain text for preview
            soup = BeautifulSoup(article["content"], 'html.parser')
            preview_text = soup.get_text()
            # Truncate preview text
            if len(preview_text) > 200:
                preview_text = preview_text[:200] + "..."

            preview_label = Gtk.Label(label=preview_text, xalign=0)
            preview_label.set_wrap(True)
            preview_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            preview_label.set_ellipsize(Pango.EllipsizeMode.END)
            preview_label.set_hexpand(True)
            preview_label.set_css_classes(["preview-label"])

            article_box.append(title_label)
            article_box.append(preview_label)

            article_row.set_child(article_box)
            article_row.article_data = article # Store the full article data

            if article["read"]:
                article_row.add_css_class("read-article")
                self.read_articles_list.append(article_row)
            else:
                self.unread_articles_list.append(article_row)

    def mark_all_as_read(self, widget):
        for feed in self.feeds:
            for article in feed["articles"]:
                article["read"] = True
        self.save_feeds()
        self.update_articles_list(self.get_all_articles())

    def get_all_articles(self):
        all_articles = []
        for feed_data in self.feeds:
            all_articles.extend(feed_data["articles"])
        return all_articles

    def load_all_feeds(self, widget):
        self.articles_spinner.start()
        self.all_feeds_button.set_sensitive(False)
        self.refresh_feeds_button.set_sensitive(False)
        threading.Thread(target=self._load_all_feeds_thread).start()

    def _load_all_feeds_thread(self):
        all_articles = []
        for feed_data in self.feeds:
            if "articles" not in feed_data:
                feed_data["articles"] = []
            feed = feedparser.parse(feed_data["url"])
            for entry in feed.entries:
                if not any(article["link"] == entry.link for article in feed_data["articles"]):
                    feed_data["articles"].append({
                        "title": entry.title,
                        "link": entry.link,
                        "content": entry.content[0].value if hasattr(entry, 'content') else entry.summary,
                        "read": False,
                        "summary": None
                    })
            all_articles.extend(feed_data["articles"])
        self.save_feeds()

        GLib.idle_add(self.update_articles_list, all_articles)
        GLib.idle_add(self.articles_spinner.stop)
        GLib.idle_add(self.all_feeds_button.set_sensitive, True)
        GLib.idle_add(self.refresh_feeds_button.set_sensitive, True)

    def refresh_all_feeds(self, widget):
        self.articles_spinner.start()
        self.all_feeds_button.set_sensitive(False)
        self.refresh_feeds_button.set_sensitive(False)
        threading.Thread(target=self._refresh_all_feeds_thread).start()

    def _refresh_all_feeds_thread(self):
        for feed_data in self.feeds:
            feed = feedparser.parse(feed_data["url"])
            for entry in feed.entries:
                if not any(article["link"] == entry.link for article in feed_data["articles"]):
                    feed_data["articles"].append({
                        "title": entry.title,
                        "link": entry.link,
                        "content": entry.content[0].value if hasattr(entry, 'content') else entry.summary,
                        "read": False,
                        "summary": None
                    })
        self.save_feeds()
        GLib.idle_add(self.update_feeds_list)
        GLib.idle_add(self.update_articles_list, self.get_all_articles())
        GLib.idle_add(self.articles_spinner.stop)
        GLib.idle_add(self.all_feeds_button.set_sensitive, True)
        GLib.idle_add(self.refresh_feeds_button.set_sensitive, True)

    def group_articles(self, widget):
        articles = []
        for row in self.unread_articles_list:
            articles.append({"title": row.article_data["title"], "url": row.article_data["link"]})
        for row in self.read_articles_list:
            articles.append({"title": row.article_data["title"], "url": row.article_data["link"]})

        with open('group_prompt.txt', 'r') as file:
            prompt = file.read()

        service = self.ai_service_combo.get_active_text()

        if service == "Gemini":
            try:
                genai.configure(api_key=config.GEMINI_API_KEY)
                model = genai.GenerativeModel(self.preferences["gemini_model"])
                response = model.generate_content(f"{prompt} --- Group the following articles: {json.dumps(articles)}")
                grouped_text = response.text
            except Exception as e:
                grouped_text = f"Error with Gemini: {e}"
        elif service == "Ollama":
            try:
                model_name = self.preferences["ollama_model"]
                response = ollama.chat(model=model_name, messages=[
                    {
                        'role': 'user',
                        'content': f"{prompt} --- Group the following articles: {json.dumps(articles)}",
                    },
                ])
                grouped_text = response['message']['content']
            except Exception as e:
                grouped_text = f"Error with Ollama: {e}"

        md = MarkdownIt()
        html = md.render(grouped_text)
        self.article_view.load_html(html, None)

class RSSReaderApplication(Adw.Application):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.connect('activate', self.on_activate)

    def on_activate(self, app):
        css_provider = Gtk.CssProvider()
        css_provider.load_from_path("style.css")
        
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.win = RSSReaderWindow(application=app)
        self.win.present()

    

if __name__ == "__main__":
    app = RSSReaderApplication(application_id="com.example.rss_reader")
    app.run(sys.argv)
