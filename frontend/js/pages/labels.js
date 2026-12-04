/* 蜂巢脾蜜检 · 标签封存 */
(function () {
  const api = "/api/labels";
  const title = "标签封存";
  async function refreshRejections() {
    const box = document.getElementById("rejection-table");
    if (!box) return;
    try {
      const data = await WX.get(api + "/rejections");
      WX.renderTable(box, data.items || [], ["id", "created_at", "actor", "detail"]);
    } catch (e) {
      box.textContent = e.message || String(e);
    }
  }
  async function refresh() {
    const rows = await WX.get(api);
    WX.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await WX.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    await refreshRejections();
  }
  function bind() {
    WX.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => WX.flash(e, true));
    const btnRej = document.getElementById("btn-refresh-rej");
    if (btnRej) btnRej.onclick = () => refreshRejections().catch((e) => WX.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await WX.post(api, body);
        WX.flash(title + "已写入");
        e.target.reset();
        await refresh();
      } catch (ex) {
        WX.flash(ex, true);
        // 拒签不产生标签行；立即刷新拒因账册，让标签席在标签页直接读到拒因留痕。
        await refreshRejections().catch(() => {});
      }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const shift = document.getElementById("cross-shift").value.trim();
        const out = await WX.get("/api/gate/snapshot?shift_no=" + encodeURIComponent(shift));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        const readyBox = document.getElementById("readiness-box");
        if (readyBox) WX.renderReadiness(readyBox, out.readiness);
        if (out.label_track) {
          const trackBox = document.getElementById("label-track-box");
          if (trackBox) {
            const t = out.label_track;
            trackBox.innerHTML =
              `<span class="chip ${t.sealable ? "ok" : "warn"}">${t.mode}</span> ` +
              `<b>${t.fill_no || "—"}</b> · 灌装态「${t.fill_status || "未知"}」 · ` +
              `${t.sealable ? "可打签" : "不可打签"}<p class="muted">${t.reason || ""}</p>`;
          }
        }
      } catch (ex) {
        WX.flash(ex, true);
      }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try {
        await WX.boot(title);
        await refresh();
      } catch (e) {
        WX.flash(e, true);
      }
    }, 50);
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
