<?php
/**
 * MODX copies new files over the old ones but never removes what a new version no longer ships.
 * Clears FormHandler's own old libraries (its 2018 Guzzle and test tools). Touches nothing outside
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
$component = MODX_CORE_PATH . 'components/formhandler/';
$shipped = json_decode((string) @file_get_contents($component . 'libraries.json'), true);
if (!is_array($shipped) || !in_array('wildbit/postmark-php', $shipped, true)) {
    $modx->log(xPDO::LOG_LEVEL_WARN, '[FormHandler] Old library files were left in place: the list of current ones could not be read.');
    return true;
}

$deleteAll = array('deleteTop' => true, 'skipDirs' => false, 'extensions' => array());
$cache = $modx->getCacheManager();
foreach ((array) glob($component . 'vendor/*/*', GLOB_ONLYDIR) as $path) {
    $library = substr($path, strlen($component . 'vendor/'));
    if (is_link($path) || strpos($library, 'composer/') === 0 || in_array($library, $shipped, true)) {
        continue;
    }
    if (!$cache->deleteTree($path . '/', $deleteAll)) {
        $modx->log(xPDO::LOG_LEVEL_WARN, '[FormHandler] Could not remove old library ' . $library);
    }
    @rmdir(dirname($path)); // only succeeds once the folder is empty
}
if (is_file($component . 'lib/Slack_Client.php')) {
    @unlink($component . 'lib/Slack_Client.php');
}
return true;
