const STATUS_LIST = [
  "Прийнято в роботу",
  "Діагностика",
  "В ремонті",
  "Готово до видачі"
];

let cachedAdminOrders = [];

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// --- Calculator ---
const calcDevice = document.getElementById("calcDevice");
const calcService = document.getElementById("calcService");
const calcUrgent = document.getElementById("calcUrgent");
const calcPriceOutput = document.getElementById("calcPriceOutput");
const calcTimeOutput = document.getElementById("calcTimeOutput");

function recalculate() {
  const mult = parseFloat(calcDevice.selectedOptions[0].dataset.mult);
  const base = parseFloat(calcService.selectedOptions[0].dataset.base);
  const time = calcService.selectedOptions[0].dataset.time;
  let total = Math.round((base * mult) / 10) * 10;
  if (calcUrgent.checked) {
    total = Math.round((total * 1.3) / 10) * 10;
  }
  calcPriceOutput.textContent = `${total} грн`;
  calcTimeOutput.textContent = calcUrgent.checked ? `Терміново (${time})` : time;
}

calcDevice.addEventListener("change", recalculate);
calcService.addEventListener("change", recalculate);
calcUrgent.addEventListener("change", recalculate);

document.getElementById("applyCalcBtn").addEventListener("click", () => {
  document.getElementById("orderDevice").value = calcDevice.value;
  const urgentText = calcUrgent.checked ? " [ТЕРМІНОВО]" : "";
  document.getElementById("orderIssue").value = `${calcService.value}${urgentText}`;
  document.getElementById("orderEstimatedPrice").value = calcPriceOutput.textContent;
  document.getElementById("orderIssue").focus();
});

document.querySelectorAll(".select-service-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.getElementById("orderDevice").value = btn.dataset.device;
    document.getElementById("orderIssue").value = btn.dataset.issue;
    document.getElementById("orderEstimatedPrice").value = btn.dataset.price;
    document.getElementById("order-section").scrollIntoView({ behavior: "smooth" });
  });
});

// --- Tracker (by Track Code OR Phone Number) ---
function renderTrackedOrderCard(order) {
  const currentIdx = STATUS_LIST.indexOf(order.status);
  const stepsHtml = STATUS_LIST.map((st, idx) => {
    let cls = "step";
    if (idx < currentIdx) cls += " done";
    if (idx === currentIdx) cls += " active";
    return `<div class="${cls}">${escapeHtml(st)}</div>`;
  }).join("");

  const commentHtml = order.admin_comment
    ? `<div class="master-note"><strong>Коментар майстра:</strong> ${escapeHtml(order.admin_comment)}</div>`
    : "";

  return `
    <div class="track-order-item">
      <div class="track-order-top">
        <div>
          <strong class="mono">${escapeHtml(order.track_code)}</strong> — <strong>${escapeHtml(order.device_type)}</strong>
        </div>
        <span class="mono" style="font-size:0.84rem; font-weight:600;">${escapeHtml(order.estimated_price)}</span>
      </div>
      <div style="font-size:0.85rem; color:var(--muted);">Роботи: ${escapeHtml(order.issue)}</div>
      ${commentHtml}
      <div class="status-steps">${stepsHtml}</div>
    </div>
  `;
}

async function lookupOrder(query) {
  const resultBox = document.getElementById("trackResult");
  const cleanQuery = query.trim();
  if (!cleanQuery) {
    resultBox.className = "alert alert-danger visible";
    resultBox.textContent = "Введіть трек-код або номер телефону.";
    return;
  }

  try {
    const res = await fetch(`/api/orders/lookup?query=${encodeURIComponent(cleanQuery)}`);
    const data = await res.json();
    if (!res.ok) {
      resultBox.className = "alert alert-danger visible";
      resultBox.textContent = data.detail || "Замовлення не знайдено.";
      return;
    }

    const orders = data.orders || [];
    const headerHtml = data.search_type === "phone"
      ? `<div class="track-list-header">Знайдено заявок за номером телефону: ${orders.length}</div>`
      : "";

    resultBox.className = "alert alert-success visible";
    resultBox.innerHTML = `
      ${headerHtml}
      <div class="track-orders-stack">
        ${orders.map(renderTrackedOrderCard).join("")}
      </div>
    `;
  } catch {
    resultBox.className = "alert alert-danger visible";
    resultBox.textContent = "Помилка з'єднання із сервером.";
  }
}

document.getElementById("trackForm").addEventListener("submit", (e) => {
  e.preventDefault();
  lookupOrder(document.getElementById("trackInput").value);
});

document.querySelectorAll(".hint-chip").forEach(chip => {
  chip.addEventListener("click", () => {
    document.getElementById("trackInput").value = chip.dataset.code;
    lookupOrder(chip.dataset.code);
  });
});

// --- Client Validation Helpers ---
function setFieldError(inputEl, errEl, show, message = "") {
  if (show) {
    inputEl.classList.add("invalid");
    if (message) errEl.textContent = message;
    errEl.classList.add("visible");
  } else {
    inputEl.classList.remove("invalid");
    errEl.classList.remove("visible");
  }
}

const clientPhoneInput = document.getElementById("clientPhone");
clientPhoneInput.addEventListener("input", () => {
  let val = clientPhoneInput.value.replace(/[\s\-\(\)]/g, "");
  if (val.startsWith("+380")) {
    clientPhoneInput.value = val.slice(3);
  } else if (val.startsWith("380")) {
    clientPhoneInput.value = val.slice(2);
  }
});

function isValidLocalUaPhone(phone) {
  const cleaned = phone.replace(/[\s\-\(\)]/g, "");
  return /^0\d{9}$/.test(cleaned);
}

function isValidEmailOrUaPhone(value) {
  const trimmed = value.trim();
  const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
  const phoneCleaned = trimmed.replace(/[\s\-\(\)]/g, "");
  const phoneRegex = /^\+?3?8?0\d{9}$/;
  return emailRegex.test(trimmed) || phoneRegex.test(phoneCleaned);
}

// --- Submit Repair Order ---
document.getElementById("orderForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const nameInput = document.getElementById("clientName");
  const phoneInput = document.getElementById("clientPhone");
  const issueInput = document.getElementById("orderIssue");
  const alertBox = document.getElementById("orderAlert");

  const nameValid = nameInput.value.trim().length >= 2;
  const phoneValid = isValidLocalUaPhone(phoneInput.value.trim());
  const issueValid = issueInput.value.trim().length >= 5;

  setFieldError(nameInput, document.getElementById("errClientName"), !nameValid);
  setFieldError(phoneInput, document.getElementById("errClientPhone"), !phoneValid);
  setFieldError(issueInput, document.getElementById("errOrderIssue"), !issueValid);

  if (!nameValid || !phoneValid || !issueValid) return;

  const cleanLocalPhone = phoneInput.value.replace(/[\s\-\(\)]/g, "");

  try {
    const res = await fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client_name: nameInput.value.trim(),
        phone: `+38${cleanLocalPhone}`,
        device_type: document.getElementById("orderDevice").value,
        issue: issueInput.value.trim(),
        estimated_price: document.getElementById("orderEstimatedPrice").value
      })
    });

    const data = await res.json();
    if (!res.ok) {
      const msg = Array.isArray(data.detail) ? data.detail[0].msg : (data.detail || "Помилка валідації");
      alertBox.className = "alert alert-danger visible";
      alertBox.textContent = msg;
      return;
    }

    alertBox.className = "alert alert-success visible";
    alertBox.innerHTML = `
      Заявку зареєстровано. Ваш код відстеження: <strong class="mono">${escapeHtml(data.track_code)}</strong>
      <button type="button" class="hint-chip" style="margin-left:8px;" onclick="document.getElementById('trackInput').value='${escapeHtml(data.track_code)}'; lookupOrder('${escapeHtml(data.track_code)}'); window.scrollTo({top:0, behavior:'smooth'});">
        Перевірити статус
      </button>
    `;
    e.target.reset();
    document.getElementById("orderEstimatedPrice").value = "За результатами діагностики";
  } catch {
    alertBox.className = "alert alert-danger visible";
    alertBox.textContent = "Не вдалося відправити заявку. Перевірте з'єднання із сервером.";
  }
});

// --- Submit B2B Form ---
document.getElementById("b2bForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const companyInput = document.getElementById("b2bCompany");
  const personInput = document.getElementById("b2bPerson");
  const contactInput = document.getElementById("b2bContact");
  const detailsInput = document.getElementById("b2bDetails");
  const alertBox = document.getElementById("b2bAlert");

  const v1 = companyInput.value.trim().length >= 2;
  const v2 = personInput.value.trim().length >= 2;
  const v3 = isValidEmailOrUaPhone(contactInput.value);
  const v4 = detailsInput.value.trim().length >= 5;

  setFieldError(companyInput, document.getElementById("errB2bCompany"), !v1);
  setFieldError(personInput, document.getElementById("errB2bPerson"), !v2);
  setFieldError(contactInput, document.getElementById("errB2bContact"), !v3);
  setFieldError(detailsInput, document.getElementById("errB2bDetails"), !v4);

  if (!v1 || !v2 || !v3 || !v4) return;

  try {
    const res = await fetch("/api/b2b", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        company_name: companyInput.value.trim(),
        contact_person: personInput.value.trim(),
        contact_info: contactInput.value.trim(),
        cooperation_type: document.getElementById("b2bType").value,
        details: detailsInput.value.trim()
      })
    });

    const data = await res.json();
    if (!res.ok) {
      const msg = Array.isArray(data.detail) ? data.detail[0].msg : (data.detail || "Перевірте коректність заповнення полів.");
      alertBox.className = "alert alert-danger visible";
      alertBox.textContent = msg;
      return;
    }

    alertBox.className = "alert alert-success visible";
    alertBox.textContent = data.message;
    e.target.reset();
  } catch {
    alertBox.className = "alert alert-danger visible";
    alertBox.textContent = "Помилка з'єднання із сервером.";
  }
});

// --- Admin Auth & Dashboard ---
const loginModal = document.getElementById("loginModal");
const adminModal = document.getElementById("adminModal");
const editOrderModal = document.getElementById("editOrderModal");

function getAdminToken() {
  return sessionStorage.getItem("techfix_admin_token");
}

document.getElementById("openAdminBtn").addEventListener("click", () => {
  if (getAdminToken()) {
    openDashboard();
  } else {
    document.getElementById("errAdminLogin").classList.remove("visible");
    document.getElementById("adminPasswordInput").value = "";
    loginModal.classList.add("open");
  }
});

document.getElementById("closeLoginModal").addEventListener("click", () => loginModal.classList.remove("open"));
document.getElementById("closeAdminModal").addEventListener("click", () => adminModal.classList.remove("open"));
document.getElementById("closeEditModal").addEventListener("click", () => editOrderModal.classList.remove("open"));
document.getElementById("cancelEditBtn").addEventListener("click", () => editOrderModal.classList.remove("open"));

document.getElementById("logoutAdminBtn").addEventListener("click", () => {
  sessionStorage.removeItem("techfix_admin_token");
  adminModal.classList.remove("open");
});

document.getElementById("adminLoginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const pwdInput = document.getElementById("adminPasswordInput");
  const errEl = document.getElementById("errAdminLogin");

  if (!pwdInput.value.trim()) {
    setFieldError(pwdInput, errEl, true, "Введіть пароль");
    return;
  }

  try {
    const res = await fetch("/api/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: pwdInput.value })
    });
    const data = await res.json();

    if (!res.ok) {
      setFieldError(pwdInput, errEl, true, data.detail || "Невірний пароль");
      return;
    }

    setFieldError(pwdInput, errEl, false);
    sessionStorage.setItem("techfix_admin_token", data.token);
    loginModal.classList.remove("open");
    openDashboard();
  } catch {
    setFieldError(pwdInput, errEl, true, "Помилка з'єднання із сервером");
  }
});

async function openDashboard() {
  adminModal.classList.add("open");
  await loadAdminData();
}

async function loadAdminData() {
  const token = getAdminToken();
  if (!token) return;

  const headers = { "Authorization": `Bearer ${token}` };

  try {
    const [ordersRes, b2bRes] = await Promise.all([
      fetch("/api/admin/orders", { headers }),
      fetch("/api/admin/b2b", { headers })
    ]);

    if (ordersRes.status === 401 || b2bRes.status === 401) {
      sessionStorage.removeItem("techfix_admin_token");
      adminModal.classList.remove("open");
      loginModal.classList.add("open");
      return;
    }

    cachedAdminOrders = await ordersRes.json();
    const b2bList = await b2bRes.json();

    const ordersBody = document.getElementById("adminOrdersBody");
    ordersBody.innerHTML = cachedAdminOrders.map(o => {
      const options = STATUS_LIST.map(st =>
        `<option value="${escapeHtml(st)}" ${st === o.status ? "selected" : ""}>${escapeHtml(st)}</option>`
      ).join("");
      const commentBadge = o.admin_comment
        ? `<div><span class="admin-comment-preview">Примітка: ${escapeHtml(o.admin_comment)}</span></div>`
        : "";
      return `
        <tr>
          <td data-label="Код"><strong class="mono">${escapeHtml(o.track_code)}</strong></td>
          <td data-label="Клієнт / Телефон">${escapeHtml(o.client_name)}<br><small class="mono" style="color:var(--muted)">${escapeHtml(o.phone)}</small></td>
          <td data-label="Пристрій та роботи">
            <strong>${escapeHtml(o.device_type)}</strong>: ${escapeHtml(o.issue)}
            ${commentBadge}
          </td>
          <td data-label="Сума"><strong class="mono">${escapeHtml(o.estimated_price)}</strong></td>
          <td data-label="Статус">
            <select class="status-select" aria-label="Статус для ${escapeHtml(o.track_code)}" onchange="updateOrderStatus('${escapeHtml(o.track_code)}', this.value)">
              ${options}
            </select>
          </td>
          <td data-label="Дії">
            <div class="action-btns">
              <button type="button" class="btn btn-outline btn-sm" onclick="openEditOrder('${escapeHtml(o.track_code)}')">Змінити</button>
              <button type="button" class="btn btn-danger btn-sm" onclick="deleteOrder('${escapeHtml(o.track_code)}')">Видалити</button>
            </div>
          </td>
        </tr>
      `;
    }).join("");

    const b2bBody = document.getElementById("adminB2bBody");
    b2bBody.innerHTML = b2bList.length ? b2bList.map(b => `
      <tr>
        <td data-label="Організація"><strong>${escapeHtml(b.company_name)}</strong></td>
        <td data-label="Контактна особа">${escapeHtml(b.contact_person)}</td>
        <td data-label="Зв'язок" class="mono" style="font-size:0.84rem;">${escapeHtml(b.contact_info)}</td>
        <td data-label="Напрям">${escapeHtml(b.cooperation_type)}</td>
        <td data-label="Деталі">${escapeHtml(b.details)}</td>
        <td data-label="Дія">
          <button type="button" class="btn btn-danger btn-sm" onclick="deleteB2b(${b.id})">Видалити</button>
        </td>
      </tr>
    `).join("") : `<tr><td colspan="6" style="text-align:center;color:var(--muted);">Нових B2B-запитів немає</td></tr>`;
  } catch {
    alert("Не вдалося завантажити дані з сервера.");
  }
}

window.openEditOrder = function(trackCode) {
  const order = cachedAdminOrders.find(item => item.track_code === trackCode);
  if (!order) return;

  document.getElementById("editTrackCode").value = order.track_code;
  document.getElementById("editTrackLabel").textContent = order.track_code;
  document.getElementById("editOrderStatus").value = order.status;
  document.getElementById("editOrderIssue").value = order.issue;
  document.getElementById("editOrderPrice").value = order.estimated_price;
  document.getElementById("editOrderComment").value = order.admin_comment || "";

  setFieldError(document.getElementById("editOrderIssue"), document.getElementById("errEditIssue"), false);
  setFieldError(document.getElementById("editOrderPrice"), document.getElementById("errEditPrice"), false);

  editOrderModal.classList.add("open");
};

document.getElementById("editOrderForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const trackCode = document.getElementById("editTrackCode").value;
  const statusVal = document.getElementById("editOrderStatus").value;
  const issueInput = document.getElementById("editOrderIssue");
  const priceInput = document.getElementById("editOrderPrice");
  const commentInput = document.getElementById("editOrderComment");

  const issueOk = issueInput.value.trim().length >= 3;
  const priceOk = priceInput.value.trim().length >= 1;

  setFieldError(issueInput, document.getElementById("errEditIssue"), !issueOk);
  setFieldError(priceInput, document.getElementById("errEditPrice"), !priceOk);
  if (!issueOk || !priceOk) return;

  const token = getAdminToken();
  try {
    const res = await fetch(`/api/admin/orders/${encodeURIComponent(trackCode)}`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${token}`
      },
      body: JSON.stringify({
        status: statusVal,
        issue: issueInput.value.trim(),
        estimated_price: priceInput.value.trim(),
        admin_comment: commentInput.value.trim()
      })
    });

    if (res.status === 401) {
      sessionStorage.removeItem("techfix_admin_token");
      editOrderModal.classList.remove("open");
      adminModal.classList.remove("open");
      loginModal.classList.add("open");
      return;
    }

    if (!res.ok) {
      alert("Не вдалося зберегти зміни. Перевірте введені дані.");
      return;
    }

    editOrderModal.classList.remove("open");
    await loadAdminData();
  } catch {
    alert("Помилка з'єднання із сервером.");
  }
});

window.updateOrderStatus = async function(trackCode, newStatus) {
  const token = getAdminToken();
  await fetch(`/api/admin/orders/${encodeURIComponent(trackCode)}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      "Authorization": `Bearer ${token}`
    },
    body: JSON.stringify({ status: newStatus })
  });
  const order = cachedAdminOrders.find(item => item.track_code === trackCode);
  if (order) order.status = newStatus;
};

window.deleteOrder = async function(trackCode) {
  if (!confirm(`Видалити замовлення ${trackCode}?`)) return;
  const token = getAdminToken();
  await fetch(`/api/admin/orders/${encodeURIComponent(trackCode)}`, {
    method: "DELETE",
    headers: { "Authorization": `Bearer ${token}` }
  });
  loadAdminData();
};

window.deleteB2b = async function(id) {
  if (!confirm("Видалити цей B2B-запит?")) return;
  const token = getAdminToken();
  await fetch(`/api/admin/b2b/${id}`, {
    method: "DELETE",
    headers: { "Authorization": `Bearer ${token}` }
  });
  loadAdminData();
};

document.getElementById("refreshAdminBtn").addEventListener("click", loadAdminData);

document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("ordersTab").style.display = btn.dataset.tab === "ordersTab" ? "block" : "none";
    document.getElementById("b2bTab").style.display = btn.dataset.tab === "b2bTab" ? "block" : "none";
  });
});
