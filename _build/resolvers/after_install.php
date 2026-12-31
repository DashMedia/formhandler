<?php
/**
 * Runs after the new files and plugin are in place.
 *
 * MODX copies new files over the old ones but never removes what a new version no longer ships, so
 * this clears FormHandler's old libraries (its 2018 Guzzle and test tools). Touches nothing outside
 * core/components/formhandler/.
 *
 * @var xPDOObject $object
 * @var array $options
 */
$action = $options[xPDOTransport::PACKAGE_ACTION];
if ($action !== xPDOTransport::ACTION_INSTALL && $action !== xPDOTransport::ACTION_UPGRADE) {
    return true;
}
$modx = $object->xpdo;

if ($modx->getOption('formhandler.plugin_was_disabled', null, false)) {
    $plugin = $modx->getObject('modPlugin', array('name' => 'FormHandler'));
    if ($plugin) {
        $plugin->set('disabled', true);
        $plugin->save();
        $modx->log(xPDO::LOG_LEVEL_WARN, '[FormHandler] The FormHandler plugin was disabled before this upgrade and still is.');
    }
}
$modx->setOption('formhandler.plugin_was_disabled', null);

/* The old autoloader needs the old libraries, so delete nothing until the new one is proven to be here */
$component = MODX_CORE_PATH . 'components/formhandler/';
$shipped = json_decode((string) @file_get_contents($component . 'libraries.json'), true);
$proven = !empty($shipped['libraries']) && !empty($shipped['autoloader']);
if ($proven) {
    foreach ($shipped['autoloader'] as $file => $hash) {
        $proven = $proven && is_file($component . $file) && sha1_file($component . $file) === $hash;
    }
}
if (!$proven) {
    $modx->log(xPDO::LOG_LEVEL_ERROR, '[FormHandler] Some of the new files did not arrive in ' . $component . '. The old libraries were left in place. Install FormHandler again.');
    return true;
}

$cache = $modx->getCacheManager();
$delete = function ($path) use ($modx, $cache) {
    if (is_dir($path) && !is_link($path)
        && !$cache->deleteTree($path . '/', array('deleteTop' => true, 'skipDirs' => false, 'extensions' => array()))) {
        $modx->log(xPDO::LOG_LEVEL_WARN, '[FormHandler] Could not remove old folder ' . $path);
    }
};
foreach ((array) glob($component . 'vendor/*/*', GLOB_ONLYDIR) as $path) {
    $library = substr($path, strlen($component . 'vendor/'));
    if (strpos($library, 'composer/') === 0) {
        continue;
    }
    if (in_array($library, $shipped['libraries'], true)) {
        $delete($path . '/tests');
        $delete($path . '/samples');
        continue;
    }
    $delete($path);
    @rmdir(dirname($path)); // only succeeds once the folder is empty
}
if (is_file($component . 'lib/Slack_Client.php')) {
    @unlink($component . 'lib/Slack_Client.php');
}
return true;
