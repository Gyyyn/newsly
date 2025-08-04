
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk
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

        self.content_view = Gtk.TextView()
        self.content_view.set_editable(False)
        self.content_view.set_wrap_mode(Gtk.WrapMode.WORD)
        self.content_scrolled_window.add(self.content_view)

        # Controls
        self.url_entry = Gtk.Entry()
        self.url_entry.set_placeholder_text("Enter RSS feed URL")
        self.grid.attach(self.url_entry, 0, 0, 1, 1)

        self.add_button = Gtk.Button(label="Add")
        self.add_button.connect("clicked", self.add_feed)
        self.grid.attach(self.add_button, 1, 0, 1, 1)

        self.remove_button = Gtk.Button(label="Remove")
        self.remove_button.connect("clicked", self.remove_feed)
        self.grid.attach(self.remove_button, 2, 0, 1, 1)

        self.import_button = Gtk.Button(label="Import OPML")
        self.import_button.connect("clicked", self.import_opml)
        self.grid.attach(self.import_button, 3, 0, 1, 1)

        self.all_feeds_button = Gtk.Button(label="All Feeds")
        self.all_feeds_button.connect("clicked", self.load_all_feeds)
        self.grid.attach(self.all_feeds_button, 0, 3, 1, 1)

        self.group_button = Gtk.Button(label="Group Stories")
        self.group_button.connect("clicked", self.group_stories)
        self.grid.attach(self.group_button, 1, 3, 1, 1)

        self.ai_service_combo = Gtk.ComboBoxText()
        self.ai_service_combo.append_text("Gemini")
        self.ai_service_combo.append_text("Ollama")
        self.ai_service_combo.set_active(0)
        self.grid.attach(self.ai_service_combo, 0, 2, 1, 1)

        self.summarize_button = Gtk.Button(label="Summarize")
        self.summarize_button.connect("clicked", self.summarize_text)
        self.grid.attach(self.summarize_button, 1, 2, 1, 1)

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

        soup = BeautifulSoup(content, 'html.parser')
        text = soup.get_text()

        buffer = self.content_view.get_buffer()
        buffer.set_text(text)

    def summarize_text(self, widget):
        buffer = self.content_view.get_buffer()
        text = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)

        with open('summarize_prompt.txt', 'r') as file:
            prompt = file.read()

        service = self.ai_service_combo.get_active_text()

        if service == "Gemini":
            try:
                genai.configure(api_key=config.GEMINI_API_KEY)
                model = genai.GenerativeModel('gemini-1.5-flash-preview-0514')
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
        buffer.set_text("")
        buffer.insert_markup(buffer.get_start_iter(), html, -1)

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
                model = genai.GenerativeModel('gemini-1.5-flash-preview-0514')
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
        buffer = self.content_view.get_buffer()
        buffer.set_text("")
        buffer.insert_markup(buffer.get_start_iter(), html, -1)

if __name__ == "__main__":
    win = RSSReader()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
