
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('WebKit', '6.0')

from gi.repository import Gtk, Adw, Gio, WebKit, Gdk, Pango, GdkPixbuf
import feedparser
from bs4 import BeautifulSoup
import google.generativeai as genai
import ollama
import config
import json
import requests
import sys
from markdown_it import MarkdownIt

class RSSReaderWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.set_default_size(1200, 800)

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(self.box)

        self.header = Adw.HeaderBar()
        self.box.append(self.header)
        

        self.flap = Adw.Flap()
        self.flap.set_vexpand(True)
        self.flap.set_hexpand(True)
        self.box.append(self.flap)

        self.load_preferences()
        self.create_ui()
        self.load_feeds()

    def open_in_browser(self, widget):
        if hasattr(self, 'current_article_url') and self.current_article_url:
            Gio.AppInfo.launch_default_for_uri(self.current_article_url)

    def on_toggle_feeds_button_clicked(self, button):
        self.flap.set_reveal_flap(not self.flap.get_reveal_flap())
        if self.flap.get_reveal_flap():
            self.toggle_feeds_button.set_icon_name("sidebar-hide-symbolic")
        else:
            self.toggle_feeds_button.set_icon_name("sidebar-show-symbolic")

    def create_ui(self):
        # Feeds list
        self.feeds_list = Gtk.ListBox()
        self.feeds_list.connect("row-activated", self.on_feed_activated)
        self.feeds_list.set_selection_mode(Gtk.SelectionMode.NONE)

        self.feeds_scrolled_window = Gtk.ScrolledWindow()
        self.feeds_scrolled_window.set_child(self.feeds_list)
        self.feeds_scrolled_window.set_margin_bottom(10)
        self.feeds_scrolled_window.set_size_request(200, -1)
        self.flap.set_flap(self.feeds_scrolled_window)

        # Articles list
        self.articles_list = Gtk.ListBox()
        self.articles_list.connect("row-activated", self.on_article_activated)
        self.articles_list.set_selection_mode(Gtk.SelectionMode.SINGLE)

        self.articles_scrolled_window = Gtk.ScrolledWindow()
        self.articles_scrolled_window.set_child(self.articles_list)
        self.articles_scrolled_window.set_margin_bottom(10)
        self.articles_scrolled_window.set_size_request(300, -1)

        # Content views (Article and Summary)
        self.article_view = WebKit.WebView()
        self.article_view.set_margin_start(10)
        self.article_view.set_margin_end(10)
        self.article_view.set_margin_top(10)
        self.article_view.set_margin_bottom(10)
        self.article_view.set_vexpand(True)
        self.article_view.set_hexpand(True)

        self.summary_view = WebKit.WebView()
        self.summary_view.set_margin_start(10)
        self.summary_view.set_margin_end(10)
        self.summary_view.set_margin_top(10)
        self.summary_view.set_margin_bottom(10)
        self.summary_view.set_vexpand(True)
        self.summary_view.set_hexpand(True)

        self.summary_overlay = Gtk.Overlay()
        self.summary_overlay.set_child(self.summary_view)

        self.reading_pane_notebook = Gtk.Notebook()
        self.reading_pane_notebook.append_page(self.article_view, Gtk.Label(label="Article"))
        self.reading_pane_notebook.append_page(self.summary_overlay, Gtk.Label(label="Summary"))
        self.reading_pane_notebook.connect("switch-page", self.on_reading_pane_page_switched)

        # Floating toolbar for content view
        self.content_toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.content_toolbar.set_halign(Gtk.Align.END)
        self.content_toolbar.set_valign(Gtk.Align.END)
        self.content_toolbar.set_margin_end(20)
        self.content_toolbar.set_margin_bottom(20)
        self.content_toolbar.add_css_class("floating-toolbar")

        self.open_browser_button = Gtk.Button(icon_name="web-browser-symbolic")
        self.open_browser_button.connect("clicked", self.open_in_browser)
        self.open_browser_button.set_sensitive(False) # Disabled until an article is selected
        self.content_toolbar.append(self.open_browser_button)

        self.summarize_button = Gtk.Button(label="✨ Summarize")
        self.summarize_button.connect("clicked", self.on_summarize_button_clicked)
        self.summarize_button.set_sensitive(False) # Disabled until an article is selected
        self.content_toolbar.append(self.summarize_button)

        self.regenerate_summary_button = Gtk.Button(icon_name="view-refresh-symbolic")
        self.regenerate_summary_button.connect("clicked", self.on_regenerate_summary_button_clicked)
        self.regenerate_summary_button.set_sensitive(False) # Disabled until an article is selected
        self.content_toolbar.append(self.regenerate_summary_button)

        self.settings_menu_button = Gtk.MenuButton(icon_name="preferences-system-symbolic")
        self.content_toolbar.append(self.settings_menu_button)

        # Create a popover for AI settings
        self.ai_settings_popover = Gtk.Popover()
        ai_settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        ai_settings_box.set_margin_start(10)
        ai_settings_box.set_margin_end(10)
        ai_settings_box.set_margin_top(10)
        ai_settings_box.set_margin_bottom(10)
        self.ai_settings_popover.set_child(ai_settings_box)

        ai_settings_box.append(Gtk.Label(label="AI Service:", xalign=0))
        self.ai_service_combo = Gtk.ComboBoxText()
        self.ai_service_combo.append_text("Gemini")
        self.ai_service_combo.append_text("Ollama")
        # Set initial active service based on preferences
        if self.preferences["ai_service"] == "Gemini":
            self.ai_service_combo.set_active(0)
        elif self.preferences["ai_service"] == "Ollama":
            self.ai_service_combo.set_active(1)
        self.ai_service_combo.connect("changed", self.on_ai_service_changed)
        ai_settings_box.append(self.ai_service_combo)

        ai_settings_box.append(Gtk.Label(label="Gemini Model:", xalign=0))
        self.gemini_model_combo = Gtk.ComboBoxText()
        self.gemini_model_combo.connect("changed", self.on_gemini_model_changed)
        ai_settings_box.append(self.gemini_model_combo)

        # Set initial state of Gemini model combo box
        if self.preferences["ai_service"] == "Gemini":
            self.gemini_model_combo.show()
        else:
            self.gemini_model_combo.hide()

        self.settings_menu_button.set_popover(self.ai_settings_popover)

        self.content_overlay = Gtk.Overlay()
        self.content_overlay.set_child(self.reading_pane_notebook)
        self.content_overlay.add_overlay(self.content_toolbar)
        self.content_overlay.set_vexpand(True)
        self.content_overlay.set_hexpand(True)

        # Paned for articles and content view
        self.articles_content_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.articles_content_paned.set_start_child(self.articles_scrolled_window)
        self.articles_content_paned.set_end_child(self.content_overlay)
        self.articles_content_paned.set_position(400) # Initial position of the divider

        self.flap.set_content(self.articles_content_paned)

        # Buttons
        self.toggle_feeds_button = Gtk.Button(icon_name="sidebar-show-symbolic")
        self.toggle_feeds_button.connect("clicked", self.on_toggle_feeds_button_clicked)
        self.header.pack_start(self.toggle_feeds_button)

        self.add_menu_button = Gtk.MenuButton(icon_name="list-add-symbolic")
        self.header.pack_start(self.add_menu_button)

        # Create a popover for the add/remove/import buttons
        self.add_remove_popover = Gtk.Popover()
        popover_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        popover_box.set_spacing(5)
        self.add_remove_popover.set_child(popover_box)

        self.add_button = Gtk.Button(label="Add Feed")
        self.add_button.connect("clicked", self.add_feed)
        popover_box.append(self.add_button)

        self.remove_button = Gtk.Button(label="Remove Feed")
        self.remove_button.connect("clicked", self.remove_feed)
        popover_box.append(self.remove_button)

        self.import_button = Gtk.Button(label="Import OPML")
        self.import_button.connect("clicked", self.import_opml)
        popover_box.append(self.import_button)

        self.add_menu_button.set_popover(self.add_remove_popover)

        self.all_feeds_button = Gtk.Button(label="All Feeds")
        self.all_feeds_button.connect("clicked", self.load_all_feeds)
        self.header.pack_start(self.all_feeds_button)

        self.group_button = Gtk.Button(label="Group Stories")
        self.group_button.connect("clicked", self.group_stories)
        self.header.pack_start(self.group_button)

        

        

        self.populate_gemini_models()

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

    def on_ai_service_changed(self, combo):
        text = combo.get_active_text()
        print(f"AI Service changed to: {text}")
        self.preferences["ai_service"] = text
        self.save_preferences()
        if text == "Gemini":
            self.gemini_model_combo.show()
        else:
            self.gemini_model_combo.hide()

    def on_gemini_model_changed(self, combo):
        model_name = combo.get_active_text()
        print(f"Gemini Model changed to: {model_name}")
        self.preferences["gemini_model"] = model_name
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
            if feed.get("favicon_url"):
                try:
                    response = requests.get(feed["favicon_url"], stream=True, timeout=5)
                    if response.status_code == 200:
                        pixbuf_loader = GdkPixbuf.PixbufLoader.new()
                        pixbuf_loader.write(response.content)
                        pixbuf_loader.close()
                        pixbuf = pixbuf_loader.get_pixbuf()
                        if pixbuf:
                            # Scale pixbuf to a reasonable size, e.g., 16x16
                            scaled_pixbuf = pixbuf.scale_simple(16, 16, GdkPixbuf.InterpType.BILINEAR)
                            favicon_image.set_from_pixbuf(scaled_pixbuf)
                except Exception as e:
                    print(f"Error loading favicon for {feed["title"]}: {e}")
            hbox.append(favicon_image)

            label = Gtk.Label(label=feed["title"], xalign=0)
            label.set_wrap(True)
            label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_hexpand(True)
            hbox.append(label)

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

        while True:
            row = self.articles_list.get_row_at_index(0)
            if not row:
                break
            self.articles_list.remove(row)

        # Display articles from the stored feed
        for article in self.feeds[selected_feed_index]["articles"]:
            article_row = Gtk.ListBoxRow()
            article_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)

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
            self.articles_list.append(article_row)

    def on_article_activated(self, widget, row):
        print(f"Article activated: {row.article_data['title']}")
        article = row.article_data
        article["read"] = True
        row.add_css_class("read-article")
        self.save_feeds()

        self.current_article_url = article["link"]
        self.open_browser_button.set_sensitive(True)
        self.summarize_button.set_sensitive(True)
        self.regenerate_summary_button.set_sensitive(True)

        content = article['content']
        self.article_view.load_html(content, None)

        if article.get("summary"):
            self.summary_view.load_html(MarkdownIt().render(article["summary"]), None)
        else:
            self.summary_view.load_html("", None) # Clear previous summary

    def on_reading_pane_page_switched(self, notebook, page, page_num):
        if page_num == 1: # Summary tab
            selected_row = self.articles_list.get_selected_row()
            if selected_row:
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
                print("Ollama model: llama2")
                response = ollama.chat(model='llama2', messages=[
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

    def load_all_feeds(self, widget):
        while True:
            row = self.articles_list.get_row_at_index(0)
            if not row:
                break
            self.articles_list.remove(row)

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
        self.save_feeds()

        for feed_data in self.feeds:
            for article in feed_data["articles"]:
                article_row = Gtk.ListBoxRow()
                article_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)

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
                article_row.article_data = article
                if article["read"]:
                    article_row.add_css_class("read-article")
                self.articles_list.append(article_row)

    def group_stories(self, widget):
        articles = []
        for row in self.articles_list:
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
                response = ollama.chat(model='llama2', messages=[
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
        css_provider.load_from_string("""
.read-article { color: grey; }
.title-label { font-weight: bold; }
.preview-label { font-size: small; }
.floating-toolbar {
    background-color: rgba(255, 255, 255, 0.7); /* White with some transparency */
    backdrop-filter: blur(5px);
    box-shadow: 0 2px 5px rgba(0, 0, 0, 0.2);
    border-radius: 10px;
    padding: 10px;
}
""")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.win = RSSReaderWindow(application=app)
        self.win.present()

if __name__ == "__main__":
    app = RSSReaderApplication(application_id="com.example.rss_reader")
    app.run(sys.argv)
