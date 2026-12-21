# Police Accountability News — website news page

Every morning this bot searches Google News for U.S. stories on **police misconduct, use of force, and police lawsuits/settlements**, keeps the last 7 days, and publishes a news page styled to match richardrivera.com. The page has **All / Misconduct & Use of Force / Lawsuits & Settlements** filter buttons and groups stories by day.

GitHub runs and hosts it for free. The GoDaddy site displays it on a News page. No email account or passwords are needed.

---

## Part 1: Put the bot on GitHub

1. Sign in at **github.com** (create a free account if needed).
2. Click **+** (top right) → **New repository**.
   - Name: `police-news-bot`
   - Visibility: **Public** (required for free GitHub Pages; the code holds no passwords or private info)
   - Click **Create repository**.
3. Click **uploading an existing file**. Open the unzipped `police-news-bot` folder and drag in **its contents**: `news_bot.py`, `README.md`, the `docs` folder, and the `.github` folder. Click **Commit changes**.
4. **Check that `.github` made it.** It's hidden on Macs by default, so press **Cmd + Shift + .** in Finder before dragging. If it's missing from the repo page: **Add file → Create new file**, name it `.github/workflows/update-page.yml`, paste in that file's contents from the zip, and click **Commit changes**.

## Part 2: Turn on the web page (GitHub Pages)

5. In the repo, go to **Settings → Pages** (left sidebar).
6. Under **Build and deployment**:
   - Source: **Deploy from a branch**
   - Branch: **main**, folder: **/docs**
   - Click **Save**.
7. Wait 1–2 minutes and refresh. A box appears at the top saying **"Your site is live at https://YOURNAME.github.io/police-news-bot/"**. Copy that address. You'll need it in Part 4.

## Part 3: Fill the page with today's news

8. Click the **Actions** tab. If you see a banner asking to enable workflows, click the green button.
9. Click **Update news page** on the left → **Run workflow** → green **Run workflow**.
10. Wait for a green ✓ (about a minute), then wait another minute for GitHub Pages to republish. Open your github.io address, and the stories should be there.

**If the run shows a red ❌ with "Permission denied" or "403" at the "Save the updated page" step:** go to **Settings → Actions → General → Workflow permissions**, choose **Read and write permissions**, click **Save**, and run it again.

## Part 4: Add the News page to the GoDaddy site

11. Log in to GoDaddy → **My Products** → next to **Websites + Marketing**, click **Edit Website**.
12. Add the page: in the **Pages** panel (or **Site Navigation**), click **+** → **Add page**, name it **News**, and make sure it's set to show in the menu.
13. On the new News page, click **Add Section**, search for **HTML**, and click **Add**.
14. In the **Custom Code** box, paste this, replacing the address with yours from step 7:

```html
<iframe src="https://YOURNAME.github.io/police-news-bot/" title="Police Accountability News" style="width:100%;height:1600px;border:0;" loading="lazy"></iframe>
```

15. Clear the section's **Title** field if you don't want a heading above the news, and set the section height to the largest option if GoDaddy offers one.
16. Click **Preview** and check both the desktop and mobile views. Then click **Publish** (or **Update Site**).

The page now updates itself every morning around **7 AM Eastern** (8 AM during daylight saving time). There's nothing to do in GoDaddy again.

---

## Customizing (all at the top of `news_bot.py`)

- **`SECTIONS`** – filter buttons and the Google News searches under each. Add a section like `"Oversight & Reform": ['"consent decree" police', '"civilian review board"']` to add a new tab.
- **`ARCHIVE_DAYS`** – how many days of stories stay up (default 7).
- **`PAGE_TITLE` / `PAGE_SUBTITLE`** – the heading text.
- **`BLOCKED_SOURCES`** – sites to always skip.
- **Update time or frequency** – edit the `cron` line in `.github/workflows/update-page.yml` (UTC). For example, `"0 12,20 * * *"` updates at 7 AM and 3 PM Eastern.

To edit a file on GitHub, open it, click the ✏️ pencil icon, make the change, and click **Commit changes**.

## Good to know

- If clicking a headline inside the GoDaddy page does nothing, the site's frame may be blocking new tabs. Let me know and I'll switch the links to open in the same window.
- The daily update saves a small commit to the repo, which also keeps GitHub from pausing the schedule.
- Stories link to the original publishers, and the page shows only headlines and sources.
