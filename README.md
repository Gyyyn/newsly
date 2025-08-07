# Newsly - Your Modern RSS Reader

Newsly is a sleek and intuitive GTK-based RSS reader application designed to keep you updated with your favorite news feeds.

## Features:

*   **Clean and Responsive UI:** Built with GTK4 and Adwaita for a modern, adaptive user experience.
*   **Asynchronous Favicon Loading:** Enjoy faster startup times with non-blocking favicon fetches.
*   **Smart Article Display:** Articles are presented in a scrollable pane with intelligent text wrapping and image resizing for optimal readability.
*   **Short Article Infobar:** Notifies you when an article is short and offers to fetch the full text from the web page.
*   **AI-Powered Summarization (Coming Soon):** Get quick summaries of articles to save time.
*   **AI-Powered Article Grouping (Coming Soon):** Group related articles for a more organized reading experience.
*   **Feed Management:** Easily add, remove, and import RSS feeds (OPML support).

## Running the application:

### From Source:

1.  **Using the `run.sh` script (recommended):**

    ```bash
    ./run.sh
    ```

2.  **Manually:**

    1.  **Activate the virtual environment:**

        ```bash
        source venv/bin/activate
        ```

    2.  **Run the application:**

        ```bash
        python main.py
        ```

### Using Flatpak:

Flatpak provides a sandboxed environment to run applications consistently across different Linux distributions.

1.  **Install Flatpak Builder (if you don't have it):**

    ```bash
    # For Debian/Ubuntu
    sudo apt install flatpak-builder
    # For Fedora
    sudo dnf install flatpak-builder
    # For Arch Linux
    sudo pacman -S flatpak-builder
    # Or your distribution's equivalent command
    ```

2.  **Add the Flathub repository (if you haven't already):**

    ```bash
    flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
    ```

3.  **Build the Flatpak application:**

    Navigate to the root of your project directory where `com.newsly.App.yaml` is located, then run:

    ```bash
    flatpak-builder --force-clean --install-deps-from=flathub --user build-dir com.newsly.App.yaml
    ```

    *   `--force-clean`: Cleans previous build artifacts.
    *   `--install-deps-from=flathub`: Automatically installs necessary SDK extensions from Flathub.
    *   `--user`: Installs the application for the current user. Omit for system-wide installation.
    *   `build-dir`: The directory where build artifacts will be stored.

4.  **Run the Flatpak application:**

    ```bash
    flatpak run com.newsly.App
    ```

This setup assumes you have a `requirements.txt` file in your project root, listing all Python dependencies.