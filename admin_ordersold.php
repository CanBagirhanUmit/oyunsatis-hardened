<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();

handle_admin_order_form('admin_ordersold.php');
$orders = db_all('SELECT * FROM orders WHERE status <> ? ORDER BY id', [ORDER_PENDING]);
render_admin_header(t('admin.orders_past'), 'admin_ordersold.php');
render_admin_orders($orders, 'admin_ordersold.php');
render_admin_footer();
