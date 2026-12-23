# Content calendar

Install the calendar packages once, then run the server from the **product folder**. Open the printed address and leave the process running. Each project uses its own `.smm-agent/.local/calendar/` database.

```sh
npm ci --prefix ../SMM-Agent/calendar --ignore-scripts --no-audit --no-fund
node ../SMM-Agent/smm.mjs calendar
```

## Review a campaign ad

Use [campaign review](../AD_SCRIPTS.md#send-one-cut-to-calendar-review) to select a single finished ad. Append the returned `calendarQuery` to the server URL or select the product and refresh. The card links to that placement in the local report. The server accepts plans only for its original platform. An existing decision belongs to that exact version and placement. Revision requests include the source directory name, package, channel and code.

The calendar reads the primary placement from the product’s local database. It verifies the script package, inputs, cover, audit, profile and media. Campaign ads need both overall quality and click motivation of at least 8/10 with zero blockers. Keep the original directory intact. A resubmission of the same eligible cut keeps its decision. A new render requires a new selection. Reposting with a second code leaves one review card.

## Review a cut

1. Select the product and refresh after rendering. A standard run needs `video.mp4`, `cover.jpg` and `timeline.json` in `renders/<run>/`. Hashes must match. The video limit is 100 MB.
2. Watch the video with sound. Expand the viewer assessment for all ten criteria. Only a current audit with **at least 8/10 and no blockers** qualifies for owner review. Changes to video, voice, subtitles, timeline or profile invalidate the audit. Weekly cuts must also match the active script. Older files and history remain available outside review.
3. To request changes, leave a comment. Find it in the revision queue or run `node ../SMM-Agent/smm.mjs revisions` in the product folder. The JSON contains the product, variant, checksum, timeline path and comment. Ask Codex to rebuild separately. Returning a cut to review keeps its version. A new render gets a separate card and requires fresh approval. Keep previous directories for history.
4. To repeat an assessment, set `PRODUCT` to the absolute `directory` from `status` and `RUN` to the render directory name. From the agent checkout run `python3 -m production.audience "$PRODUCT" "$PRODUCT/renders/$RUN"`. Refresh the calendar. A changed brief requires a new edit.

The evaluator uses production lines and Tesseract text recognition. It compares the audio mix to the voice track and checks subtitle timing. Screen URLs may be misread. Review claims, facial expression and lip sync yourself. Measure actual clicks separately.

## Schedule through Buffer

1. Choose TikTok or Instagram Reels. Check caption, date, time, time zone, publishing mode and disclosures. Save one local plan per channel and version, even before approval. The grid uses browser time and the form retains your chosen zone. A saved plan stays local even after its due time.
2. Connect Buffer through OAuth. Add the intended channels in Buffer first. Select the organization, load its channels, explicitly choose the destination account and save the plan again.
3. After approving the cut, open the Buffer handoff and review the final package. Confirm the exact version, account and time. The final scheduling button uploads the video and calls `create_post`. Repeat for each channel. This integration uses reminders for personal Instagram accounts. Finish reminders on the phone with appropriate disclosures. Check third-party brand disclosures separately.
4. Request a status update and verify the scheduled time in Buffer. Edit or cancel sent jobs there. If the response is lost, retries are blocked. The calendar checks for a unique match on account, time, text and video ID. Inspect the queue manually if uncertain to avoid duplicate posts.

The built-in [Buffer MCP](https://developers.buffer.com/guides/integrations/mcp.html) client uses the [TypeScript SDK](https://github.com/modelcontextprotocol/typescript-sdk) independently of global Codex settings. MP4 uploads use a temporary URL on `uploads.buffer.com`. A confirmation lasts five minutes and is bound to the version, plan and session. Changes invalidate it.

## Weekly plans

Have Codex prepare `production/weeks/YYYY-MM-DD.json` in the product directory. Use the week start as `week`, set `zone` and supply seven consecutive `items`. Give each day a unique story slug, date, code, two hooks, script variants with blocks, references and two slots. Use `tiktok` and `instagram` for slot platforms, local date and time in `local`, and a caption in `text`. Use research from the same product. See the [week reader](weeks.mjs) and [test cases](weeks.test.mjs).

Run `node ../SMM-Agent/smm.mjs metrics status` from the product folder. Check the effective order before rendering. The grid uses browser time and the HTML export uses campaign time. A saved MP4 plan overrides its corresponding suggested slot until you delete the local plan. An internal day code alone cannot attribute orders. Use [placement codes](../ops/README.md#attribute-sales).

For direct commands from the agent checkout, set `PRODUCT` as above and `WEEK` to the week start. Replace `intro-A` with an actual variant backed by a recipe and media. Keep the original weekly brief after rendering because its hash binds the cut.

```sh
python3 -m production.engine "$PRODUCT" intro-A --week "$WEEK"
node calendar/export-week.mjs "$PRODUCT" "$WEEK"
```

## Research links

The opening's research link requires the SHA-256 of `production/briefs.json` to match `brief_sha256` in `timeline.json` and the opening line to match the variant. Sources include `intel.json`, `visuals.json`, the briefs and optional `keyword-research.json` and `hook-research.json`. Set shared captions in `series` by slug. Saved plans take precedence. Rebuild the standalone report with `node calendar/research.mjs "$PRODUCT"` from the agent root.

## Storage and standalone mode

The server listens on `127.0.0.1`. Decisions persist in `calendar.sqlite`. OAuth and one-time confirmations live in memory. Reconnect after restarting. Disconnecting leaves submitted jobs intact. Refresh their status manually.

For legacy standalone data under the agent's `products/<brand>/`, open `Content Calendar.command` on macOS or run the commands below from the agent checkout. The default [standalone calendar](http://127.0.0.1:47841/) uses `.local/calendar/`. Use `SMM_PORT`, `STUDIO_ROOT` and `SMM_DATA` to isolate another instance. Run one server per database.

```sh
npm ci --prefix calendar --ignore-scripts --no-audit --no-fund
node calendar/server.mjs
```

Run `node --test calendar/*.test.mjs` from the agent checkout. Tests use temporary databases and simulated Buffer responses.
