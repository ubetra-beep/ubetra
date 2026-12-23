/* Media Library UI: tag/niche search, collector jobs, Domme-gated playback. */
(function () {
  function mediaUrl(dynamicId, kind, video) {
    const token = encodeURIComponent(state.token || "");
    return `/api/dynamics/${dynamicId}/media/${kind}/${encodeURIComponent(video.creator)}/${encodeURIComponent(video.name)}?token=${token}`;
  }

  window.renderMediaLibrary = function renderMediaLibrary(dynamicId) {
    setViewContent(el("p", { className: "muted" }, "Loading media library…"));
    const selectedTags = new Set();
    let creatorFilter = "";
    let queryText = "";

    async function load() {
      const [status, library] = await Promise.all([
        api(`/dynamics/${dynamicId}/media/status`),
        api(`/dynamics/${dynamicId}/media/library`).catch((err) => {
          if (String(err.message || "").includes("not enabled")) return null;
          throw err;
        }),
      ]);
      return { status, library };
    }

    function paint(bundle) {
      const status = bundle.status || {};
      const library = bundle.library;
      const stack = el("div", { className: "stack" }, [
        buildHubHeader(dynamicId, "Media library", {
          subtitle: "Search RedGIFs by tag or niche. Full playback is granted by the Domme.",
          sectionFilter: "playtime",
        }),
        el("button", {
          className: "ghost-btn",
          type: "button",
          onClick: () => navigate(`/dynamic/${dynamicId}/assistant`),
        }, "← Back to Playtime"),
      ]);

      if (!status.feature_enabled) {
        stack.appendChild(el("div", { className: "card stack" }, [
          el("p", {}, "Media library is off for this dynamic."),
          el("button", {
            className: "primary-btn",
            type: "button",
            onClick: () => openAppFeaturesPanel(dynamicId, "playtime"),
          }, "Enable in Application features"),
        ]));
        setViewContent(stack);
        return;
      }

      const playback = library?.playback || status;
      const banner = el("div", { className: `card media-playback-banner${playback.preview_only ? " preview-only" : ""}` }, [
        el("p", {}, playback.preview_only
          ? "Preview only — full playback granted by Domme"
          : "Full playback"),
        el("p", { className: "muted" }, playback.preview_only
          ? "You can watch the first few frames. Ask your Domme to grant the full video."
          : (playback.paired
            ? (playback.full_playback_granted ? "The submissive currently has full playback." : "Paired default: the submissive sees a short preview.")
            : "Unpaired setup has full access until a partner joins.")),
      ]);
      if (playback.can_grant) {
        banner.appendChild(el("button", {
          className: playback.full_playback_granted ? "ghost-btn" : "primary-btn",
          type: "button",
          onClick: async () => {
            await api(`/dynamics/${dynamicId}/media/playback-grant`, {
              method: "PUT",
              body: JSON.stringify({ granted: !playback.full_playback_granted }),
            });
            refresh();
          },
        }, playback.full_playback_granted ? "Revoke full playback" : "Grant full playback"));
      }
      stack.appendChild(banner);

      const error = el("div", { className: "error hidden" });
      stack.appendChild(error);

      const search = el("input", { type: "search", placeholder: "Search creator, title, or tag", value: queryText });
      const creatorSelect = el("select");
      creatorSelect.appendChild(el("option", { value: "" }, "All creators"));
      (library?.creators || []).forEach((row) => {
        const opt = el("option", { value: row.id }, `${row.title} (${row.count})`);
        if (row.id === creatorFilter) opt.selected = true;
        creatorSelect.appendChild(opt);
      });
      const applyBtn = el("button", { className: "primary-btn", type: "button" }, "Search");
      stack.appendChild(el("div", { className: "card stack" }, [
        el("h2", {}, "Search"),
        search,
        creatorSelect,
        applyBtn,
      ]));

      const chips = el("div", { className: "media-tag-chips" });
      (library?.tags || []).forEach((tag) => {
        const on = selectedTags.has(tag.id);
        chips.appendChild(el("button", {
          className: `media-tag-chip${on ? " on" : ""}`,
          type: "button",
          onClick: () => {
            if (selectedTags.has(tag.id)) selectedTags.delete(tag.id);
            else selectedTags.add(tag.id);
            refresh();
          },
        }, `${tag.title} (${tag.count})`));
      });
      stack.appendChild(el("div", { className: "card stack" }, [
        el("h2", {}, "Tags / niches"),
        library?.tags?.length ? chips : el("p", { className: "muted" }, "No tags yet. Collect videos so .info.json sidecars can be indexed."),
      ]));

      applyBtn.addEventListener("click", () => {
        queryText = search.value.trim();
        creatorFilter = creatorSelect.value;
        refresh();
      });
      search.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") applyBtn.click();
      });

      const grid = el("div", { className: "media-grid" });
      const videos = library?.videos || [];
      if (!videos.length) {
        grid.appendChild(el("p", { className: "muted" }, "No videos match. Collect from RedGIFs or drop files into vault/redgifs/<creator>/."));
      }
      videos.forEach((video) => {
        const card = el("div", { className: "card stack media-card" });
        const src = playback.preview_only
          ? mediaUrl(dynamicId, "preview", video)
          : mediaUrl(dynamicId, "stream", video);
        card.appendChild(el("video", {
          className: "media-player",
          src,
          controls: "true",
          playsinline: "true",
          preload: "metadata",
        }));
        card.appendChild(el("p", {}, video.title || video.name));
        card.appendChild(el("p", { className: "muted" }, video.creator));
        if (video.tags?.length) {
          card.appendChild(el("p", { className: "muted" }, video.tags.join(" · ")));
        }
        if (playback.preview_only) {
          card.appendChild(el("p", { className: "muted" }, "Preview only — full playback granted by Domme"));
        }
        if (playback.you_are_dominant || !playback.paired) {
          card.appendChild(el("button", {
            className: "ghost-btn",
            type: "button",
            onClick: async () => {
              if (!confirm(`Delete ${video.name}?`)) return;
              try {
                await api(`/dynamics/${dynamicId}/media/file/${encodeURIComponent(video.creator)}/${encodeURIComponent(video.name)}`, {
                  method: "DELETE",
                });
                refresh();
              } catch (err) {
                error.textContent = err.message;
                error.classList.remove("hidden");
              }
            },
          }, "Delete"));
        }
        grid.appendChild(card);
      });
      stack.appendChild(el("div", { className: "card stack" }, [
        el("h2", {}, `Library (${library?.count || 0})`),
        grid,
      ]));

      const collectQuery = el("input", { type: "text", placeholder: "Creator, RedGIFs URL, or niche" });
      const collectTag = el("input", { type: "text", placeholder: "Optional tag / niche filter" });
      const collectKind = el("select");
      [["auto", "Auto"], ["creator", "Creator"], ["url", "URL"], ["tag", "Tag / niche"]].forEach(([id, label]) => {
        collectKind.appendChild(el("option", { value: id }, label));
      });
      const useAi = el("input", { type: "checkbox", id: "media-use-ai" });
      const jobsBox = el("div", { className: "stack" });
      const historyBox = el("div", { className: "stack" });
      const collectorNote = status.collector?.available
        ? "Collector sidecar is reachable."
        : (status.collector?.detail || "Collector is off. Start with docker compose --profile media up -d.");
      stack.appendChild(el("div", { className: "card stack" }, [
        el("h2", {}, "Collect from RedGIFs"),
        el("p", { className: "muted" }, collectorNote),
        el("p", { className: "muted" }, status.ai?.configured
          ? `AI uses your UBETRA key (${status.ai.provider} / ${status.ai.model}).`
          : "Add an AI key in Settings to use smart niche search. No separate collector key is needed."),
        collectKind,
        collectQuery,
        collectTag,
        el("label", { className: "row" }, [useAi, el("span", {}, "Use AI to expand this request")]),
        el("div", { className: "row wrap" }, [
          el("button", {
            className: "primary-btn",
            type: "button",
            onClick: async () => {
              error.classList.add("hidden");
              try {
                await api(`/dynamics/${dynamicId}/media/collect`, {
                  method: "POST",
                  body: JSON.stringify({
                    query: collectQuery.value.trim(),
                    kind: collectKind.value,
                    tag: collectTag.value.trim(),
                    use_ai: useAi.checked,
                    limit: 5,
                  }),
                });
                refresh();
              } catch (err) {
                error.textContent = err.message;
                error.classList.remove("hidden");
              }
            },
          }, "Collect"),
          el("button", {
            className: "ghost-btn",
            type: "button",
            onClick: async () => {
              error.classList.add("hidden");
              try {
                const plan = await api(`/dynamics/${dynamicId}/media/ai/suggest`, {
                  method: "POST",
                  body: JSON.stringify({ query: collectQuery.value.trim() || queryText || "suggest niches" }),
                });
                error.classList.add("hidden");
                jobsBox.prepend(el("p", { className: "muted" }, plan.summary || (plan.niches || []).join(", ") || plan.detail || "No suggestions"));
              } catch (err) {
                error.textContent = err.message;
                error.classList.remove("hidden");
              }
            },
          }, "Suggest niches"),
        ]),
        el("h3", {}, "Jobs"),
        jobsBox,
        el("h3", {}, "History"),
        historyBox,
      ]));

      setViewContent(stack);

      Promise.all([
        api(`/dynamics/${dynamicId}/media/jobs`).catch(() => ({ jobs: [] })),
        api(`/dynamics/${dynamicId}/media/history`).catch(() => ({ history: [] })),
      ]).then(([jobs, hist]) => {
        (jobs.jobs || []).slice(0, 8).forEach((job) => {
          jobsBox.appendChild(el("p", { className: "muted" }, `${job.status}: ${job.query}${job.tag ? " #" + job.tag : ""}`));
        });
        if (!(jobs.jobs || []).length) jobsBox.appendChild(el("p", { className: "muted" }, "No jobs yet."));
        (hist.history || []).slice(0, 8).forEach((row) => {
          historyBox.appendChild(el("p", { className: "muted" }, `${row.event || "event"} ${row.query || row.job_id || ""}`));
        });
        if (!(hist.history || []).length) historyBox.appendChild(el("p", { className: "muted" }, "No history yet."));
      });
    }

    async function refresh() {
      try {
        const status = await api(`/dynamics/${dynamicId}/media/status`);
        let library = null;
        if (status.feature_enabled) {
          const params = new URLSearchParams();
          if (queryText) params.set("q", queryText);
          if (creatorFilter) params.set("creator", creatorFilter);
          if (selectedTags.size) params.set("tags", [...selectedTags].join(","));
          const suffix = params.toString() ? `?${params}` : "";
          library = await api(`/dynamics/${dynamicId}/media/library${suffix}`);
        }
        paint({ status, library });
      } catch (err) {
        setViewContent(el("p", { className: "error" }, err.message));
      }
    }

    refresh();
  };
})();
