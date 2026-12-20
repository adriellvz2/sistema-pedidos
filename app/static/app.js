"use strict";

const $ = (id) => document.getElementById(id);
const BRL = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
});
const STATUS_LABEL = {
  pending: "Pendente",
  paid: "Pago",
  shipped: "Enviado",
  delivered: "Entregue",
  cancelled: "Cancelado",
};
const NEXT_STATUS = {
  pending: ["paid", "Marcar como pago"],
  paid: ["shipped", "Marcar como enviado"],
  shipped: ["delivered", "Marcar como entregue"],
};

let token = localStorage.getItem("pedidos_token") || "";
let me = null;
let products = [];
const cart = new Map(); // product_id -> {product, quantity}
let authMode = "login";

function toast(message) {
  const el = $("toast");
  el.textContent = message;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 3200);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(path, { ...options, headers });
  if (response.status === 401 && token) {
    logout(false);
    throw new Error("Sessão expirada. Entre de novo.");
  }
  if (!response.ok) {
    let detail = "Algo deu errado. Tente de novo.";
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) {
        detail = body.detail.map((e) => e.msg).join("; ");
      }
    } catch { /* mantém a mensagem padrão */ }
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
}

function setAuthMode(mode) {
  authMode = mode;
  $("tab-login").classList.toggle("active", mode === "login");
  $("tab-register").classList.toggle("active", mode === "register");
  $("name-field").hidden = mode !== "register";
  $("auth-name").required = mode === "register";
  $("auth-submit").textContent = mode === "register" ? "Criar conta" : "Entrar";
}

function logout(notify = true) {
  token = "";
  me = null;
  localStorage.removeItem("pedidos_token");
  renderSession();
  if (notify) toast("Você saiu da conta.");
}

function renderSession() {
  const logged = Boolean(me);
  $("session-label").textContent = logged ? `Olá, ${me.name}` : "Visitante";
  $("logout-btn").hidden = !logged;
  $("auth-card").hidden = logged;
  $("orders-card").hidden = !logged;
  $("sell-card").hidden = !logged;
}

async function loadMe() {
  if (!token) { renderSession(); return; }
  try {
    me = await api("/me");
  } catch {
    token = "";
    localStorage.removeItem("pedidos_token");
    me = null;
  }
  renderSession();
}

async function loadCatalog() {
  const params = new URLSearchParams();
  const q = $("search").value.trim();
  const category = $("category-filter").value.trim();
  if (q) params.set("q", q);
  if (category) params.set("category", category);
  const query = params.toString() ? `?${params}` : "";
  products = await api(`/products${query}`);
  renderCatalog();
}

function renderCatalog() {
  const box = $("catalog");
  $("catalog-empty").hidden = products.length > 0;
  box.innerHTML = products.map((p) => `
    <article class="product">
      <div class="row between">
        <span class="badge">${escapeHtml(p.category)}</span>
        ${p.stock > 0
          ? `<span class="meta">${p.stock} em estoque</span>`
          : '<span class="badge out">Esgotado</span>'}
      </div>
      <h3>${escapeHtml(p.name)}</h3>
      <p class="meta">${escapeHtml(p.description || "")}</p>
      <div class="price">${BRL.format(Number(p.price))}</div>
      <button type="button" data-add="${p.id}" ${p.stock === 0 ? "disabled" : ""}>
        Adicionar ao carrinho
      </button>
    </article>`).join("");
  box.querySelectorAll("[data-add]").forEach((btn) => {
    btn.addEventListener("click", () => addToCart(Number(btn.dataset.add)));
  });
}

function addToCart(productId) {
  const product = products.find((p) => p.id === productId);
  if (!product) return;
  const line = cart.get(productId) || { product, quantity: 0 };
  if (line.quantity >= product.stock) {
    toast("Você já pegou todo o estoque disponível.");
    return;
  }
  line.quantity += 1;
  cart.set(productId, line);
  renderCart();
  toast(`${product.name} no carrinho.`);
}

function renderCart() {
  const box = $("cart-items");
  if (cart.size === 0) {
    box.innerHTML = '<p class="hint">Carrinho vazio.</p>';
  } else {
    box.innerHTML = [...cart.values()].map(({ product, quantity }) => `
      <div class="cart-line">
        <div class="row between">
          <strong>${escapeHtml(product.name)}</strong>
          <span>${BRL.format(Number(product.price) * quantity)}</span>
        </div>
        <div class="row between qty">
          <span class="meta">${BRL.format(Number(product.price))} cada</span>
          <span class="row">
            <button type="button" data-dec="${product.id}">−</button>
            <strong>${quantity}</strong>
            <button type="button" data-inc="${product.id}">+</button>
            <button type="button" class="danger" data-remove="${product.id}">Remover</button>
          </span>
        </div>
      </div>`).join("");
    box.querySelectorAll("[data-inc]").forEach((b) =>
      b.addEventListener("click", () => addToCart(Number(b.dataset.inc))));
    box.querySelectorAll("[data-dec]").forEach((b) =>
      b.addEventListener("click", () => changeQty(Number(b.dataset.dec), -1)));
    box.querySelectorAll("[data-remove]").forEach((b) =>
      b.addEventListener("click", () => {
        cart.delete(Number(b.dataset.remove));
        renderCart();
      }));
  }
  const total = [...cart.values()]
    .reduce((sum, { product, quantity }) => sum + Number(product.price) * quantity, 0);
  $("cart-total").textContent = BRL.format(total);
}

function changeQty(productId, delta) {
  const line = cart.get(productId);
  if (!line) return;
  line.quantity += delta;
  if (line.quantity <= 0) cart.delete(productId);
  renderCart();
}

async function checkout() {
  if (!me) { toast("Entre na sua conta para finalizar o pedido."); return; }
  if (cart.size === 0) { toast("Carrinho vazio."); return; }
  const items = [...cart.values()].map(({ product, quantity }) => ({
    product_id: product.id,
    quantity,
  }));
  try {
    const order = await api("/orders", {
      method: "POST",
      body: JSON.stringify({ items }),
    });
    cart.clear();
    renderCart();
    toast(`Pedido #${order.id} criado: ${BRL.format(Number(order.total))}.`);
    await Promise.all([loadCatalog(), loadOrders(), loadMyProducts()]);
  } catch (error) {
    toast(error.message);
    await loadCatalog();
  }
}

async function loadOrders() {
  if (!me) return;
  const orders = await api("/orders");
  const box = $("orders");
  if (orders.length === 0) {
    box.innerHTML = '<p class="hint">Nenhum pedido ainda.</p>';
    return;
  }
  box.innerHTML = orders.map((order) => {
    const next = NEXT_STATUS[order.status];
    const canCancel = ["pending", "paid"].includes(order.status);
    return `
    <article class="order">
      <div class="order-head">
        <strong>Pedido #${order.id}</strong>
        <span class="status ${order.status}">${STATUS_LABEL[order.status] || order.status}</span>
        <strong>${BRL.format(Number(order.total))}</strong>
      </div>
      <p class="hint">${order.items.map((i) =>
        `${i.quantity}× ${escapeHtml(i.product_name)} (${BRL.format(Number(i.unit_price))})`
      ).join(" · ")}</p>
      <div class="row">
        ${next ? `<button type="button" data-advance="${order.id}" data-status="${next[0]}">${next[1]}</button>` : ""}
        ${canCancel ? `<button type="button" class="danger" data-cancel="${order.id}">Cancelar pedido</button>` : ""}
      </div>
    </article>`;
  }).join("");
  box.querySelectorAll("[data-advance]").forEach((b) =>
    b.addEventListener("click", () => advanceOrder(b.dataset.advance, b.dataset.status)));
  box.querySelectorAll("[data-cancel]").forEach((b) =>
    b.addEventListener("click", () => cancelOrder(b.dataset.cancel)));
}

async function advanceOrder(orderId, status) {
  try {
    await api(`/orders/${orderId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    toast(`Pedido #${orderId}: ${STATUS_LABEL[status]}.`);
    await loadOrders();
  } catch (error) { toast(error.message); }
}

async function cancelOrder(orderId) {
  try {
    await api(`/orders/${orderId}/cancel`, { method: "POST" });
    toast(`Pedido #${orderId} cancelado; estoque restaurado.`);
    await Promise.all([loadOrders(), loadCatalog(), loadMyProducts()]);
  } catch (error) { toast(error.message); }
}

async function loadMyProducts() {
  if (!me) return;
  const mine = await api("/products/mine");
  const box = $("my-products");
  if (mine.length === 0) {
    box.innerHTML = '<p class="hint">Você ainda não cadastrou produtos.</p>';
    return;
  }
  box.innerHTML = mine.map((p) => `
    <div class="my-product row between">
      <span><strong>${escapeHtml(p.name)}</strong>
        <span class="meta">· ${escapeHtml(p.category)} · estoque ${p.stock}${p.active ? "" : " · inativo"}</span>
      </span>
      <span class="row">
        <strong>${BRL.format(Number(p.price))}</strong>
        <button type="button" class="danger" data-del-product="${p.id}">Excluir</button>
      </span>
    </div>`).join("");
  box.querySelectorAll("[data-del-product]").forEach((b) =>
    b.addEventListener("click", async () => {
      try {
        await api(`/products/${b.dataset.delProduct}`, { method: "DELETE" });
        toast("Produto excluído.");
        await Promise.all([loadCatalog(), loadMyProducts()]);
      } catch (error) { toast(error.message); }
    }));
}

$("tab-login").addEventListener("click", () => setAuthMode("login"));
$("tab-register").addEventListener("click", () => setAuthMode("register"));
$("logout-btn").addEventListener("click", () => logout());
$("search-btn").addEventListener("click", () => loadCatalog().catch((e) => toast(e.message)));
$("search").addEventListener("keydown", (e) => {
  if (e.key === "Enter") loadCatalog().catch((err) => toast(err.message));
});
$("checkout-btn").addEventListener("click", checkout);
$("refresh-orders").addEventListener("click", () =>
  loadOrders().catch((e) => toast(e.message)));

$("auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const email = $("auth-email").value.trim();
  const password = $("auth-password").value;
  try {
    if (authMode === "register") {
      await api("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          name: $("auth-name").value.trim(),
          email,
          password,
        }),
      });
    }
    const data = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    token = data.access_token;
    localStorage.setItem("pedidos_token", token);
    await loadMe();
    await Promise.all([loadOrders(), loadMyProducts()]);
    toast(`Bem-vindo, ${me.name}!`);
  } catch (error) { toast(error.message); }
});

$("product-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/products", {
      method: "POST",
      body: JSON.stringify({
        name: $("p-name").value.trim(),
        category: $("p-category").value.trim(),
        price: $("p-price").value,
        stock: Number($("p-stock").value),
        description: $("p-description").value.trim() || null,
        active: true,
      }),
    });
    event.target.reset();
    $("p-stock").value = "1";
    toast("Produto cadastrado e já está no catálogo.");
    await Promise.all([loadCatalog(), loadMyProducts()]);
  } catch (error) { toast(error.message); }
});

(async function init() {
  setAuthMode("login");
  renderCart();
  await loadMe();
  await loadCatalog();
  if (me) await Promise.all([loadOrders(), loadMyProducts()]);
})().catch((error) => toast(error.message));
