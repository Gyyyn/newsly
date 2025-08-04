
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('WebKit2', '4.0')
from gi.repository import Gtk, Gdk, WebKit2
import feedparser
from bs4 import BeautifulSoup
import google.generativeai as genai
import ollama
import config
import json
import listparser
from markdown_it import MarkdownIt

class RSSReader(Gtk.Window):
    def __init__(self):
        Gtk.Window.__init__(self, title="RSS Reader")
        self.set_default_size(1200, 800)

        self.grid = Gtk.Grid()
        self.add(self.grid)

        self.create_ui()
        self.load_feeds()

    def create_ui(self):
        self.grid.set_column_spacing(10)
        self.grid.set_row_spacing(10)
        self.grid.set_margin_top(10)
        self.grid.set_margin_bottom(10)
        self.grid.set_margin_start(10)
        self.grid.set_margin_end(10)

        # Paned for feeds, articles, and content
        self.main_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.grid.attach(self.main_paned, 0, 1, 4, 1)

        # Left pane for feeds
        self.feeds_scrolled_window = Gtk.ScrolledWindow()
        self.feeds_scrolled_window.set_hexpand(True)
        self.feeds_scrolled_window.set_vexpand(True)
        self.main_paned.add1(self.feeds_scrolled_window)

        self.feeds_list = Gtk.ListBox()
        self.feeds_scrolled_window.add(self.feeds_list)
        self.feeds_list.connect("row-activated", self.on_feed_activated)

        # Middle pane for articles
        self.articles_scrolled_window = Gtk.ScrolledWindow()
        self.articles_scrolled_window.set_hexpand(True)
        self.articles_scrolled_window.set_vexpand(True)
        self.main_paned.add2(self.articles_scrolled_window)

        self.articles_list = Gtk.ListBox()
        self.articles_scrolled_window.add(self.articles_list)
        self.articles_list.connect("row-activated", self.on_article_activated)

        # Right pane for content
        self.content_scrolled_window = Gtk.ScrolledWindow()
        self.content_scrolled_window.set_hexpand(True)
        self.content_scrolled_window.set_vexpand(True)
        self.grid.attach(self.content_scrolled_window, 4, 1, 1, 1)

        self.content_view = WebKit2.WebView()
        self.content_scrolled_window.add(self.content_view)

        # Controls
        feed_management_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.grid.attach(feed_management_box, 0, 0, 4, 1)

        self.url_entry = Gtk.Entry()
        self.url_entry.set_placeholder_text("Enter RSS feed URL")
        feed_management_box.pack_start(self.url_entry, True, True, 0)

        self.add_button = Gtk.Button(label="Add")
        self.add_button.connect("clicked", self.add_feed)
        feed_management_box.pack_start(self.add_button, False, False, 0)

        self.remove_button = Gtk.Button(label="Remove")
        self.remove_button.connect("clicked", self.remove_feed)
        feed_management_box.pack_start(self.remove_button, False, False, 0)

        self.import_button = Gtk.Button(label="Import OPML")
        self.import_button.connect("clicked", self.import_opml)
        feed_management_box.pack_start(self.import_button, False, False, 0)

        content_actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.grid.attach(content_actions_box, 0, 2, 4, 1)

        self.all_feeds_button = Gtk.Button(label="All Feeds")
        self.all_feeds_button.connect("clicked", self.load_all_feeds)
        content_actions_box.pack_start(self.all_feeds_button, False, False, 0)

        self.group_button = Gtk.Button(label="Group Stories")
        self.group_button.connect("clicked", self.group_stories)
        content_actions_box.pack_start(self.group_button, False, False, 0)

        self.ai_service_combo = Gtk.ComboBoxText()
        self.ai_service_combo.append_text("Gemini")
        self.ai_service_combo.append_text("Ollama")
        self.ai_service_combo.set_active(0)
        self.ai_service_combo.connect("changed", self.on_ai_service_changed)
        content_actions_box.pack_start(self.ai_service_combo, False, False, 0)

        self.gemini_model_combo = Gtk.ComboBoxText()
        content_actions_box.pack_start(self.gemini_model_combo, False, False, 0)

        self.summarize_button = Gtk.Button(label="Summarize")
        self.summarize_button.connect("clicked", self.summarize_text)
        content_actions_box.pack_start(self.summarize_button, False, False, 0)

        self.populate_gemini_models()

    def populate_gemini_models(self):
        try:
            genai.configure(api_key=config.GEMINI_API_KEY)
            for model in genai.list_models():
                if 'generateContent' in model.supported_generation_methods:
                    self.gemini_model_combo.append_text(model.name)
            self.gemini_model_combo.set_active(0)
        except Exception as e:
            print(f"Error listing Gemini models: {e}")

    def on_ai_service_changed(self, combo):
        text = combo.get_active_text()
        if text == "Gemini":
            self.gemini_model_combo.show()
        else:
            self.gemini_model_combo.hide()

    def load_feeds(self):
        try:
            with open("feeds.json", "r") as f:
                self.feeds = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.feeds = []

        self.update_feeds_list()

    def save_feeds(self):
        with open("feeds.json", "w") as f:
            json.dump(self.feeds, f)

    def update_feeds_list(self):
        for child in self.feeds_list.get_children():
            self.feeds_list.remove(child)

        for feed in self.feeds:
            row = Gtk.ListBoxRow()
            label = Gtk.Label(label=feed["title"], xalign=0)
            row.add(label)
            row.feed_url = feed["url"]
            self.feeds_list.add(row)

        self.feeds_list.show_all()

    def add_feed(self, widget):
        url = self.url_entry.get_text()
        if not url:
            return

        feed = feedparser.parse(url)
        self.feeds.append({"title": feed.feed.title, "url": url})
        self.save_feeds()
        self.update_feeds_list()
        self.url_entry.set_text("")

    def remove_feed(self, widget):
        selected_row = self.feeds_list.get_selected_row()
        if not selected_row:
            return

        feed_url = selected_row.feed_url
        self.feeds = [feed for feed in self.feeds if feed["url"] != feed_url]
        self.save_feeds()
        self.update_feeds_list()

    def import_opml(self, widget):
        dialog = Gtk.FileChooserDialog(
            title="Please choose an OPML file",
            parent=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK
        )

        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            filename = dialog.get_filename()
            opml = listparser.parse(filename)
            for feed in opml.feeds:
                self.feeds.append({"title": feed.title, "url": feed.url})
            self.save_feeds()
            self.update_feeds_list()

        dialog.destroy()

    def on_feed_activated(self, widget, row):
        feed_url = row.feed_url
        feed = feedparser.parse(feed_url)

        for child in self.articles_list.get_children():
            self.articles_list.remove(child)

        for entry in feed.entries:
            article_row = Gtk.ListBoxRow()
            label = Gtk.Label(label=entry.title, xalign=0)
            article_row.add(label)
            article_row.entry = entry
            self.articles_list.add(article_row)

        self.articles_list.show_all()

    def on_article_activated(self, widget, row):
        entry = row.entry
        if hasattr(entry, 'content'):
            content = entry.content[0].value
        else:
            content = entry.summary

        self.content_view.load_html(content, None)

    def summarize_text(self, widget):
        # This is a placeholder for the get_text method
        # Since WebView does not have a get_text method, we need to get the text from the entry
        # This is not ideal, but it's the only way to get the text
        selected_row = self.articles_list.get_selected_row()
        if not selected_row:
            return
        entry = selected_row.entry
        if hasattr(entry, 'content'):
            content = entry.content[0].value
        else:
            content = entry.summary

        soup = BeautifulSoup(content, 'html.parser')
        text = soup.get_text()

        with open('summarize_prompt.txt', 'r') as file:
            prompt = file.read()

        service = self.ai_service_combo.get_active_text()

        if service == "Gemini":
            try:
                genai.configure(api_key=config.GEMINI_API_KEY)
                model = genai.GenerativeModel(self.gemini_model_combo.get_active_text())
                response = model.generate_content(f"{prompt} --- Summarize the following text: {text}")
                summary = response.text
            except Exception as e:
                summary = f"Error with Gemini: {e}"
        elif service == "Ollama":
            try:
                response = ollama.chat(model='llama2', messages=[
                    {
                        'role': 'user',
                        'content': f"{prompt} --- Summarize the following text: {text}",
                    },
                ])
                summary = response['message']['content']
            except Exception as e:
                summary = f"Error with Ollama: {e}"

        md = MarkdownIt()
        html = md.render(summary)
        self.content_view.load_html(html, None)

    def load_all_feeds(self, widget):
        for child in self.articles_list.get_children():
            self.articles_list.remove(child)

        for feed_data in self.feeds:
            feed = feedparser.parse(feed_data["url"])
            for entry in feed.entries:
                article_row = Gtk.ListBoxRow()
                label = Gtk.Label(label=entry.title, xalign=0)
                article_row.add(label)
                article_row.entry = entry
                self.articles_list.add(article_row)

        self.articles_list.show_all()

    def group_stories(self, widget):
        articles = []
        for row in self.articles_list.get_children():
            articles.append({"title": row.entry.title, "url": row.entry.link})

        with open('group_prompt.txt', 'r') as file:
            prompt = file.read()

        service = self.ai_service_combo.get_active_text()

        if service == "Gemini":
            try:
                genai.configure(api_key=config.GEMINI_API_KEY)
                model = genai.GenerativeModel(self.gemini_model_combo.get_active_text())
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
        self.content_view.load_html(html, None)

if __name__ == "__main__":
    win = RSSReader()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
