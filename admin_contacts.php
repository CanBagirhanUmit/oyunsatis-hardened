<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();

if (isset($_POST['delete'])) {
    handle_form(
        fn() => db_run('DELETE FROM contacts WHERE id = ?', [post_id('delete')]),
        t('admin_contacts.deleted'),
        'admin_contacts.php'
    );
}
$contacts = db_all('SELECT * FROM contacts ORDER BY id');
render_admin_header(t('admin.contacts'), 'admin_contacts.php');
?>
        <?php if ($contacts === []): ?>
        <p class="panel empty"><?= e(t('admin_contacts.none')) ?></p>
        <?php else: ?>
        <div class="panel table-scroll">
            <table>
                <thead>
                    <tr>
                        <th><?= e(t('admin_contacts.sender')) ?></th>
                        <th><?= e(t('admin_contacts.date')) ?></th>
                        <th><?= e(t('contact.message')) ?></th>
                        <th><?= e(t('common.delete')) ?></th>
                    </tr>
                </thead>
                <tbody>
                    <?php foreach ($contacts as $contact): ?>
                    <tr>
                        <td><strong><?= e($contact['name']) ?></strong><small><?= e($contact['email']) ?></small></td>
                        <td class="dates"><?= e($contact['date']) ?></td>
                        <td class="message-text"><?= e($contact['message']) ?></td>
                        <td><?php render_post_button('admin_contacts.php', 'delete', $contact['id'], t('common.delete')); ?></td>
                    </tr>
                    <?php endforeach; ?>
                </tbody>
            </table>
        </div>
        <?php endif; ?>
<?php render_admin_footer();
