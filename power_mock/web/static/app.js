const API_BASE = "/_power_mock/api";
    let routesCache = [];
    let lastInspectResult = null;

    const el = (id) => document.getElementById(id);

    const STATUS_LABELS = {
      200: "200 نجاح",
      201: "201 إنشاء",
      202: "202 مقبول",
      204: "204 فارغ",
      400: "400 خطأ",
      401: "401 غير مصرح",
      403: "403 ممنوع",
      404: "404 مفقود",
      500: "500 عطل",
    };

    function formatStatusBadge(code) {
      return STATUS_LABELS[code] || String(code);
    }

    function showToast(message, isError = false) {
      const container = el("toast-container");
      const toast = document.createElement("div");
      toast.className = "toast " + (isError ? "err" : "ok");
      toast.textContent = message;
      container.appendChild(toast);
      setTimeout(() => toast.remove(), 3500);
    }

    function showAlert(targetId, message, isError = false) {
      const box = el(targetId);
      box.textContent = message;
      box.className = "alert show " + (isError ? "alert-error" : "alert-success");
      setTimeout(() => box.classList.remove("show"), 5000);
    }

    function switchTab(tabId) {
      document.querySelectorAll(".tab-btn").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.tab === tabId);
      });
      document.querySelectorAll(".tab-panel").forEach((panel) => {
        panel.classList.toggle("active", panel.id === tabId);
      });
      if (tabId === "tab-logs") {
        fetchLogs();
      }
    }

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    function escapeHtml(text) {
      const div = document.createElement("div");
      div.textContent = String(text ?? "");
      return div.innerHTML;
    }

    function parseJsonSafe(rawText, fieldName) {
      const trimmed = rawText.trim();
      if (!trimmed) {
        throw new Error(`حقل ${fieldName} فارغ.`);
      }
      try {
        return JSON.parse(trimmed);
      } catch (err) {
        throw new Error(`صيغة JSON غير صحيحة في ${fieldName}: ${err.message}`);
      }
    }

    window.setStatusPreset = (code) => { el("status_code").value = code; };
    window.setDelayPreset = (ms) => { el("delay_ms").value = ms; };

    window.applyRouteTemplate = function(type) {
      resetForm();
      if (type === "login") {
        el("method").value = "POST";
        el("path").value = "/api/login";
        el("status_code").value = 200;
        el("delay_ms").value = 200;
        el("description").value = "تسجيل دخول";
        el("body").value = JSON.stringify({ success: true, token: "demo-token-123", user: { name: "أحمد" } }, null, 2);
      } else if (type === "user") {
        el("method").value = "GET";
        el("path").value = "/api/profile/{id}";
        el("status_code").value = 200;
        el("delay_ms").value = 0;
        el("description").value = "ملف مستخدم";
        el("body").value = JSON.stringify({ id: "{{id}}", name: "سارة", active: true }, null, 2);
      }
      showToast("تمت تعبئة القالب");
    };

    async function fetchRoutes() {
      try {
        const res = await fetch(`${API_BASE}/routes`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || data.detail || "تعذر جلب المسارات");
        routesCache = data.routes || [];
        const activeCount = routesCache.filter((r) => r.enabled).length;
        el("routes-count").textContent = routesCache.length;
        el("stat-total").textContent = routesCache.length;
        el("stat-active").textContent = activeCount;
        renderRoutes();
      } catch (err) {
        showAlert("routes-alert", err.message, true);
      }
    }

    function renderRoutes() {
      const container = el("routes-list");
      const query = el("route-search").value.trim().toLowerCase();
      const methodFilter = el("route-method-filter").value;

      const filtered = routesCache.filter((route) => {
        const matchesMethod = methodFilter === "ALL" || route.method === methodFilter;
        const matchesQuery =
          !query ||
          route.path.toLowerCase().includes(query) ||
          (route.description || "").toLowerCase().includes(query);
        return matchesMethod && matchesQuery;
      });

      if (!filtered.length) {
        container.innerHTML = `<div class="empty-state">لا توجد مسارات.</div>`;
        return;
      }

      container.innerHTML = filtered.map((route) => {
        const statusClass = route.status_code >= 400 ? "err" : "ok";
        const disabledClass = route.enabled ? "" : "disabled";
        const toggleLabel = route.enabled ? "إيقاف" : "تشغيل";
        const toggleClass = route.enabled ? "btn-warning" : "btn-success";
        return `
          <div class="route-item ${disabledClass}">
            <div class="route-top">
              <div class="route-meta">
                <span class="method-badge m-${escapeHtml(route.method)}">${escapeHtml(route.method)}</span>
                <span class="route-path">${escapeHtml(route.path)}</span>
              </div>
              <div style="display:flex; gap:6px; flex-wrap:wrap;">
                <span class="status-chip ${statusClass}">${escapeHtml(formatStatusBadge(route.status_code))}</span>
                ${route.delay_ms > 0 ? `<span class="status-chip">${route.delay_ms}ms</span>` : ""}
                <span class="status-chip">${route.enabled ? "شغال" : "متوقف"}</span>
              </div>
            </div>
            ${route.description ? `<div class="route-desc">${escapeHtml(route.description)}</div>` : ""}
            <div class="route-actions">
              <button type="button" class="btn btn-primary btn-sm" onclick="quickTestRoute('${route.id}')">اختبار</button>
              <button type="button" class="btn btn-secondary btn-sm" onclick="copyJsFetch('${route.id}')">نسخ كود JS</button>
              <button type="button" class="btn btn-secondary btn-sm" onclick="copyCurl('${route.id}')">نسخ cURL</button>
              <button type="button" class="btn ${toggleClass} btn-sm" onclick="toggleRoute('${route.id}')">${toggleLabel}</button>
              <button type="button" class="btn btn-secondary btn-sm" onclick="editRoute('${route.id}')">تعديل</button>
              <button type="button" class="btn btn-danger btn-sm" onclick="deleteRoute('${route.id}')">حذف</button>
            </div>
          </div>
        `;
      }).join("");
    }

    el("route-search").addEventListener("input", renderRoutes);
    el("route-method-filter").addEventListener("change", renderRoutes);

    window.copyJsFetch = async function(routeId) {
      const route = routesCache.find((r) => r.id === routeId);
      if (!route) return;
      const resolvedPath = route.path.replace(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g, "1");
      const url = `${window.location.origin}${resolvedPath}`;
      const hasBody = ["POST", "PUT", "PATCH"].includes(route.method);
      const snippet = hasBody
        ? `fetch("${url}", {\n  method: "${route.method}",\n  headers: { "Content-Type": "application/json" },\n  body: JSON.stringify({})\n}).then(r => r.json()).then(console.log);`
        : `fetch("${url}").then(r => r.json()).then(console.log);`;
      try {
        await navigator.clipboard.writeText(snippet);
        showToast("تم نسخ كود JS");
      } catch (_) {
        showToast(snippet);
      }
    };

    window.copyCurl = async function(routeId) {
      const route = routesCache.find((r) => r.id === routeId);
      if (!route) return;
      const resolvedPath = route.path.replace(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g, "1");
      const url = `${window.location.origin}${resolvedPath}`;
      const cmd = `curl -X ${route.method} "${url}"`;
      try {
        await navigator.clipboard.writeText(cmd);
        showToast("تم نسخ cURL");
      } catch (_) {
        showToast(cmd);
      }
    };

    async function fetchLogs() {
      try {
        const res = await fetch(`${API_BASE}/logs`);
        const data = await res.json();
        const logs = data.logs || [];
        el("logs-count").textContent = logs.length;
        el("stat-logs").textContent = logs.length;
        const tbody = el("logs-tbody");
        if (!logs.length) {
          tbody.innerHTML = `<tr><td colspan="5" class="empty-state">لا توجد طلبات مسجلة بعد.</td></tr>`;
          return;
        }
        tbody.innerHTML = logs.map((entry) => {
          const timeStr = new Date(entry.timestamp).toLocaleTimeString("en-GB", { hour12: false });
          const statusClass = entry.status_code >= 400 ? "err" : "ok";
          return `
            <tr>
              <td class="ltr">${escapeHtml(timeStr)}</td>
              <td><span class="method-badge m-${escapeHtml(entry.method)}">${escapeHtml(entry.method)}</span></td>
              <td class="ltr">${escapeHtml(entry.path)}</td>
              <td><span class="status-chip ${statusClass}">${escapeHtml(formatStatusBadge(entry.status_code))}</span></td>
              <td class="ltr">${entry.response_time_ms} ms</td>
            </tr>
          `;
        }).join("");
      } catch (err) {
        console.error("Failed to fetch logs:", err);
      }
    }

    function resetForm() {
      el("route-id").value = "";
      el("method").value = "GET";
      el("status_code").value = 200;
      el("path").value = "";
      el("delay_ms").value = 0;
      el("description").value = "";
      el("headers").value = "{}";
      el("body").value = '{\n  "message": "Hello from Power Development"\n}';
      el("enabled").checked = true;
      el("form-title").textContent = "إضافة مسار جديد";
      el("submit-btn").textContent = "حفظ المسار";
      el("reset-form-btn").style.display = "none";
    }

    window.editRoute = function(routeId) {
      const route = routesCache.find((r) => r.id === routeId);
      if (!route) return;
      el("route-id").value = route.id;
      el("method").value = route.method;
      el("status_code").value = route.status_code;
      el("path").value = route.path;
      el("delay_ms").value = route.delay_ms;
      el("description").value = route.description || "";
      el("headers").value = JSON.stringify(route.headers || {}, null, 2);
      el("body").value = JSON.stringify(route.body ?? {}, null, 2);
      el("enabled").checked = Boolean(route.enabled);
      el("form-title").textContent = "تعديل المسار";
      el("submit-btn").textContent = "تحديث المسار";
      el("reset-form-btn").style.display = "inline-flex";
      switchTab("tab-routes");
      window.scrollTo({ top: 0, behavior: "smooth" });
    };

    window.toggleRoute = async function(routeId) {
      try {
        const res = await fetch(`${API_BASE}/routes/${routeId}/toggle`, { method: "PATCH" });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || data.detail || "تعذر التحديث");
        showToast(data.message || "تم التحديث");
        await fetchRoutes();
      } catch (err) {
        showToast(err.message, true);
      }
    };

    window.deleteRoute = async function(routeId) {
      if (!confirm("هل أنت متأكد من حذف هذا المسار؟")) return;
      try {
        const res = await fetch(`${API_BASE}/routes/${routeId}`, { method: "DELETE" });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || data.detail || "تعذر الحذف");
        if (el("route-id").value === routeId) resetForm();
        showToast(data.message || "تم الحذف");
        await fetchRoutes();
      } catch (err) {
        showToast(err.message, true);
      }
    };

    window.quickTestRoute = async function(routeId) {
      const route = routesCache.find((r) => r.id === routeId);
      if (!route) return;
      const resolvedPath = route.path.replace(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g, "1");
      const testBox = el("quick-test-box");
      const testMeta = el("test-meta");
      const testOutput = el("test-output");

      testMeta.textContent = `${route.method} ${resolvedPath} ...`;
      testOutput.textContent = "جاري الاختبار...";
      testBox.classList.add("show");

      const started = performance.now();
      try {
        const fetchOpts = { method: route.method };
        if (["POST", "PUT", "PATCH"].includes(route.method)) {
          fetchOpts.headers = { "Content-Type": "application/json" };
          fetchOpts.body = JSON.stringify({ test: true });
        }
        const res = await fetch(resolvedPath, fetchOpts);
        const elapsed = (performance.now() - started).toFixed(1);
        const rawText = await res.text();
        let formatted = rawText;
        try {
          formatted = JSON.stringify(JSON.parse(rawText), null, 2);
        } catch (_) {}

        testMeta.textContent = `${route.method} ${resolvedPath} -> HTTP ${res.status} (${elapsed} ms)`;
        testOutput.textContent = formatted;
        await fetchLogs();
      } catch (err) {
        testMeta.textContent = `${route.method} ${resolvedPath} -> فشل`;
        testOutput.textContent = err.message;
      }
    };

    el("format-json-btn").addEventListener("click", () => {
      try {
        const parsed = parseJsonSafe(el("body").value, "بيانات الرد");
        el("body").value = JSON.stringify(parsed, null, 2);
      } catch (err) {
        showAlert("form-alert", err.message, true);
      }
    });

    el("reset-form-btn").addEventListener("click", resetForm);
    el("clear-btn").addEventListener("click", resetForm);
    el("refresh-routes-btn").addEventListener("click", fetchRoutes);
    el("refresh-logs-btn").addEventListener("click", fetchLogs);
    el("close-test-btn").addEventListener("click", () => el("quick-test-box").classList.remove("show"));

    el("clear-logs-btn").addEventListener("click", async () => {
      try {
        await fetch(`${API_BASE}/logs`, { method: "DELETE" });
        showToast("تم مسح السجل");
        await fetchLogs();
      } catch (_) {
        showToast("تعذر مسح السجل", true);
      }
    });

    el("route-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        let pathVal = el("path").value.trim();
        if (!pathVal) {
          throw new Error("يرجى إدخال المسار.");
        }
        if (!pathVal.startsWith("/")) {
          pathVal = "/" + pathVal;
          el("path").value = pathVal;
        }

        const headersText = el("headers").value.trim() || "{}";
        const parsedHeaders = parseJsonSafe(headersText, "Headers");
        if (typeof parsedHeaders !== "object" || Array.isArray(parsedHeaders) || parsedHeaders === null) {
          throw new Error("Headers يجب أن يكون كائن JSON.");
        }

        const parsedBody = parseJsonSafe(el("body").value, "بيانات الرد");

        const payload = {
          method: el("method").value,
          path: pathVal,
          status_code: Number(el("status_code").value) || 200,
          delay_ms: Number(el("delay_ms").value) || 0,
          description: el("description").value.trim(),
          headers: parsedHeaders,
          body: parsedBody,
          enabled: el("enabled").checked,
        };

        const routeId = el("route-id").value;
        const url = routeId ? `${API_BASE}/routes/${routeId}` : `${API_BASE}/routes`;
        const method = routeId ? "PUT" : "POST";

        const res = await fetch(url, {
          method,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) {
          const detailMsg = Array.isArray(data.details)
            ? data.details.map((d) => d.msg).join(" | ")
            : (data.error || data.detail || "حدث خطأ أثناء الحفظ");
          throw new Error(detailMsg);
        }

        showToast(data.message || "تم الحفظ");
        resetForm();
        await fetchRoutes();
      } catch (err) {
        showAlert("form-alert", err.message, true);
      }
    });
    window.fillInspectPreset = function(url, method) {
      el("inspect-url").value = url;
      el("inspect-method").value = method || "GET";
      el("inspect-headers").value = "{}";
      el("inspect-body").value = "";
    };

    el("copy-inspect-btn").addEventListener("click", async () => {
      const text = el("inspect-output").textContent;
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        showToast("تم نسخ النتيجة");
      } catch (_) {}
    });

    el("inspect-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = el("inspect-submit-btn");
      try {
        const urlVal = el("inspect-url").value.trim();
        if (!urlVal || (!urlVal.startsWith("http://") && !urlVal.startsWith("https://"))) {
          throw new Error("يرجى إدخال رابط يبدأ بـ http:// أو https://");
        }

        const headersText = el("inspect-headers").value.trim() || "{}";
        const parsedHeaders = parseJsonSafe(headersText, "Headers");
        if (typeof parsedHeaders !== "object" || Array.isArray(parsedHeaders) || parsedHeaders === null) {
          throw new Error("Headers يجب أن يكون كائن JSON.");
        }

        const method = el("inspect-method").value;
        const bodyRaw = el("inspect-body").value.trim();
        let parsedBody = null;
        if (bodyRaw && ["POST", "PUT", "PATCH"].includes(method)) {
          try {
            parsedBody = JSON.parse(bodyRaw);
          } catch (_) {
            parsedBody = bodyRaw;
          }
        }

        btn.disabled = true;
        btn.textContent = "جاري الفحص...";
        el("save-as-mock-btn").style.display = "none";

        const res = await fetch(`${API_BASE}/inspect`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            method,
            url: urlVal,
            headers: parsedHeaders,
            body: parsedBody,
            timeout_seconds: Number(el("inspect-timeout").value) || 15,
          }),
        });

        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || data.error || "فشل الفحص");
        }

        lastInspectResult = {
          method,
          url: data.final_url || urlVal,
          status_code: data.status_code,
          body: data.body,
          is_json: data.is_json,
        };

        el("inspect-meta").textContent = `${method} ${lastInspectResult.url} -> HTTP ${data.status_code} (${data.response_time_ms} ms)`;
        el("inspect-output").textContent = data.is_json
          ? JSON.stringify(data.body, null, 2)
          : String(data.body ?? "");
        el("inspect-result-box").classList.add("show");
        el("save-as-mock-btn").style.display = "inline-flex";
        await fetchLogs();
      } catch (err) {
        showAlert("inspect-alert", err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "فحص";
      }
    });

    el("save-as-mock-btn").addEventListener("click", () => {
      if (!lastInspectResult) return;
      try {
        const parsedUrl = new URL(lastInspectResult.url);
        el("route-id").value = "";
        el("method").value = lastInspectResult.method;
        el("path").value = parsedUrl.pathname || "/";
        el("status_code").value = lastInspectResult.status_code;
        el("delay_ms").value = 0;
        el("description").value = parsedUrl.hostname;
        el("headers").value = "{}";
        el("body").value = lastInspectResult.is_json
          ? JSON.stringify(lastInspectResult.body, null, 2)
          : JSON.stringify({ raw: String(lastInspectResult.body ?? "") }, null, 2);
        el("enabled").checked = true;
        el("form-title").textContent = "إضافة مسار جديد";
        el("submit-btn").textContent = "حفظ المسار";
        el("reset-form-btn").style.display = "none";
        switchTab("tab-routes");
        window.scrollTo({ top: 0, behavior: "smooth" });
        showToast("تم نقل البيانات إلى نموذج المحاكاة");
      } catch (_) {
        showAlert("inspect-alert", "تعذر تحويل الرابط.", true);
      }
    });
    fetchRoutes();
    fetchLogs();
    setInterval(fetchLogs, 4000);
