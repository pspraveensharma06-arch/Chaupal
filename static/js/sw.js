// Raay service worker: shows the 8 PM Aaj Ka Sawaal reminder.
self.addEventListener("push", (event) => {
  let data = { title: "Chaupaal", body: "Aaj Ka Sawaal live hai", url: "/aaj/" };
  try { data = Object.assign(data, event.data.json()); } catch (_) {}
  event.waitUntil(self.registration.showNotification(data.title, {
    body: data.body, icon: "/static/img/icon-192.png", badge: "/static/img/icon-192.png", data: { url: data.url },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/aaj/";
  event.waitUntil(clients.matchAll({ type: "window" }).then((list) => {
    for (const c of list) { if (c.url.endsWith(url) && "focus" in c) return c.focus(); }
    return clients.openWindow(url);
  }));
});
