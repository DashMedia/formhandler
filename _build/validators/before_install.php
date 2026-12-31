<?php
/**
 * Runs before anything is changed. Refuses to install over files that can't be replaced: MODX would
 * carry on with a mix of old and new files, which can stop every page on the site from loading.
 *
 * @var xPDOTransport $transport
 * @var array $options
 */
if ($options[xPDOTransport::PACKAGE_ACTION] === xPDOTransport::ACTION_UNINSTALL) {
    return true;
}

$modx = $transport->xpdo;
if ($modx->getOption('formhandler.plugin_was_disabled', null, null) !== null) {
    return true; // MODX runs this again for every element in the package: only the first run counts
}
$component = MODX_CORE_PATH . 'components/formhandler';
$locked = null;
if (!is_dir($component) && (is_link($component) || !is_writable(dirname($component)))) {
    $locked = $component;
} elseif (is_dir($component)) {
    $entries = new RecursiveIteratorIterator(
        new RecursiveCallbackFilterIterator(
            new RecursiveDirectoryIterator($component, FilesystemIterator::SKIP_DOTS),
            function ($entry) {
                $broken_link = $entry->isLink() && !file_exists($entry->getPathname());
                return $entry->getFilename() !== '.git' && !$broken_link;
            }
        ),
        RecursiveIteratorIterator::SELF_FIRST,
        RecursiveIteratorIterator::CATCH_GET_CHILD
    );
    $locked = is_writable($component) ? null : $component;
    foreach ($entries as $entry) {
        if ($locked !== null) {
            break;
        }
        if (!$entry->isWritable()) {
            $locked = $entry->getPathname();
        }
    }
}
if ($locked !== null) {
    $modx->log(xPDO::LOG_LEVEL_ERROR, '[FormHandler] Nothing was installed, because MODX is not allowed to change ' . $locked
        . '. Make it, and everything in ' . $component . ', writable by the web server, then install again.');
    return false;
}

/* The upgrade would switch a disabled plugin back on. after_install.php puts this back. */
$plugin = $modx->getObject('modPlugin', array('name' => 'FormHandler'));
$modx->setOption('formhandler.plugin_was_disabled', $plugin && $plugin->get('disabled') ? 1 : 0);
return true;
