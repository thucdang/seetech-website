(function () {
  var STORAGE_KEY = "seetech_wp_rfq_basket";
  var basket = [];

  try {
    var saved = localStorage.getItem(STORAGE_KEY);
    if (saved) basket = JSON.parse(saved) || [];
  } catch (e) {
    basket = [];
  }

  function saveBasket() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(basket));
    } catch (e) {}
    renderBadge();
  }

  function renderBadge() {
    var total = basket.reduce(function (sum, it) {
      return sum + (it.quantity || 1);
    }, 0);
    var badges = document.querySelectorAll(".js-rfq-badge");
    for (var i = 0; i < badges.length; i++) {
      badges[i].textContent = String(total);
    }
  }

  function openDrawer() {
    var backdrop = document.getElementById("seetechRfqBackdrop");
    if (!backdrop) return;
    renderDrawerItems();
    backdrop.classList.add("open");
  }

  function closeDrawer() {
    var backdrop = document.getElementById("seetechRfqBackdrop");
    if (backdrop) backdrop.classList.remove("open");
  }

  function renderDrawerItems() {
    var container = document.getElementById("seetechRfqItems");
    var formWrap = document.getElementById("seetechRfqForm");
    if (!container) return;

    if (basket.length === 0) {
      container.innerHTML =
        '<p style="text-align:center;color:#6b7280;padding:24px 0;">Giỏ báo giá đang trống. Nhấn "+ Thêm vào Báo giá (RFQ)" trên thiết bị để thêm.</p>';
      if (formWrap) formWrap.style.display = "none";
      return;
    }

    if (formWrap) formWrap.style.display = "block";
    var html = "";
    basket.forEach(function (it, idx) {
      html +=
        '<div class="rfq-item">' +
        '<div style="font-weight:700;color:#1f2937;font-size:13px;">' + escapeHtml(it.productName) + "</div>" +
        '<div style="font-size:11px;color:#6b7280;">' + escapeHtml(it.brand || "SEETECH") + " · Model: " + escapeHtml(it.model || it.slug) + "</div>" +
        '<div class="rfq-item-row">' +
        '<div>' +
        '<button type="button" class="qty-btn js-qty-dec" data-idx="' + idx + '">-</button> ' +
        '<strong style="margin:0 8px;">' + (it.quantity || 1) + "</strong> " +
        '<button type="button" class="qty-btn js-qty-inc" data-idx="' + idx + '">+</button>' +
        "</div>" +
        '<button type="button" class="js-qty-del" data-idx="' + idx + '" style="background:none;border:0;color:#dc2626;cursor:pointer;font-size:12px;font-weight:700;">Xóa</button>' +
        "</div>" +
        "</div>";
    });
    container.innerHTML = html;
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function addItem(slug, productName, model, brand, qty) {
    var existing = basket.find(function (x) { return x.slug === slug; });
    if (existing) {
      existing.quantity = (existing.quantity || 1) + (qty || 1);
    } else {
      basket.push({ slug: slug, productName: productName, model: model, brand: brand, quantity: qty || 1 });
    }
    saveBasket();
    openDrawer();
  }

  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".js-add-rfq");
    if (btn) {
      var qtyInput = document.getElementById("seetechDetailQty");
      var q = btn.dataset.useDetailQty === "1" && qtyInput ? parseInt(qtyInput.value || "1", 10) : 1;
      addItem(btn.dataset.slug, btn.dataset.name, btn.dataset.model, btn.dataset.brand, Math.max(1, q));
      return;
    }

    if (e.target.closest(".js-open-rfq-drawer")) {
      openDrawer();
      return;
    }

    if (e.target.id === "seetechRfqBackdrop" || e.target.closest(".js-close-rfq-drawer")) {
      closeDrawer();
      return;
    }

    var dec = e.target.closest(".js-qty-dec");
    if (dec) {
      var idx = parseInt(dec.dataset.idx, 10);
      if (basket[idx].quantity > 1) basket[idx].quantity -= 1;
      else basket.splice(idx, 1);
      saveBasket();
      renderDrawerItems();
      return;
    }

    var inc = e.target.closest(".js-qty-inc");
    if (inc) {
      var idx2 = parseInt(inc.dataset.idx, 10);
      basket[idx2].quantity += 1;
      saveBasket();
      renderDrawerItems();
      return;
    }

    var del = e.target.closest(".js-qty-del");
    if (del) {
      basket.splice(parseInt(del.dataset.idx, 10), 1);
      saveBasket();
      renderDrawerItems();
      return;
    }
  });

  document.addEventListener("DOMContentLoaded", function () {
    renderBadge();
    var form = document.getElementById("seetechRfqForm");
    if (!form) return;

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (basket.length === 0) return;

      var statusBox = document.getElementById("seetechRfqStatus");
      var submitBtn = form.querySelector("button[type=submit]");
      if (submitBtn) submitBtn.disabled = true;
      if (statusBox) {
        statusBox.style.display = "block";
        statusBox.textContent = "Đang gửi yêu cầu báo giá...";
      }

      var payload = {
        company_name: form.querySelector("[name=company_name]").value,
        contact_person: form.querySelector("[name=contact_person]").value,
        email: form.querySelector("[name=email]").value,
        phone: form.querySelector("[name=phone]").value,
        customer_notes: form.querySelector("[name=customer_notes]").value,
        website_hp: form.querySelector("[name=website_hp]").value,
        items: basket.map(function (it) {
          return { slug: it.slug, product_name: it.productName, model: it.model, quantity: it.quantity };
        }),
      };

      var endpoint = (window.SeetechRfqConfig && window.SeetechRfqConfig.endpoint) || "/wp-json/seetech/v1/rfq";
      fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (data && data.success) {
            basket = [];
            saveBasket();
            renderDrawerItems();
            form.reset();
            if (statusBox) {
              statusBox.style.background = "#ecfdf5";
              statusBox.style.borderColor = "#34d399";
              statusBox.style.color = "#065f46";
              statusBox.textContent = data.message || ("Đã tiếp nhận " + (data.rfq_number || "RFQ"));
            }
          } else {
            if (statusBox) statusBox.textContent = (data && data.message) || "Không gửi được yêu cầu. Vui lòng kiểm tra lại thông tin.";
          }
        })
        .catch(function () {
          if (statusBox) statusBox.textContent = "Lỗi kết nối mạng. Vui lòng thử lại hoặc gọi Hotline 0937 668 993.";
        })
        .finally(function () {
          if (submitBtn) submitBtn.disabled = false;
        });
    });
  });
})();
