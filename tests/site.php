<?php
/* Reads and changes the test site: php site.php <folder> <command> [args]. Prints JSON. */
if (PHP_SAPI !== 'cli') {
    exit(1);
}
list(, $site, $command) = $argv;
$args = array_slice($argv, 3);
require_once $site . '/config.core.php';
require_once MODX_CORE_PATH . 'model/modx/modx.class.php';
$modx = new modX();
$modx->initialize('mgr');
$modx->user = $modx->getObject('modUser', array('username' => 'tester'));
$modx->user->set('sudo', true);
$modx->setLogTarget('ECHO');
$modx->setLogLevel(modX::LOG_LEVEL_ERROR);

function fail($message)
{
    fwrite(STDERR, $message . "\n");
    exit(1);
}

$out = array();
switch ($command) {
    case 'install-from-modx.com': // signature
        $provider = $modx->getObject('transport.modTransportProvider', array('name' => 'modx.com'));
        $package = $provider->transfer($args[0]);
        if (!$package) fail('Could not download ' . $args[0]);
        if (!$package->install()) fail('Could not install ' . $args[0]);
        break;

    case 'install-file': // path to a .transport.zip
        copy($args[0], MODX_CORE_PATH . 'packages/' . basename($args[0]));
        $modx->runProcessor('workspace/packages/scanlocal');
        $response = $modx->runProcessor('workspace/packages/install', array('signature' => basename($args[0], '.transport.zip')));
        if ($response->isError()) fail('Could not install: ' . $response->getMessage());
        break;

    case 'packages':
        foreach ($modx->getCollection('transport.modTransportPackage') as $package) {
            $out[$package->get('signature')] = !empty($package->get('installed'));
        }
        break;

    case 'set': // key value [key value ...]
        foreach (array_chunk($args, 2) as $pair) {
            $setting = $modx->getObject('modSystemSetting', $pair[0]);
            if (!$setting) {
                $setting = $modx->newObject('modSystemSetting');
                $setting->set('key', $pair[0]);
            }
            $setting->set('value', $pair[1]);
            $setting->save();
        }
        break;

    case 'settings': // prefix
        foreach ($modx->getCollection('modSystemSetting', array('key:LIKE' => $args[0] . '%')) as $setting) {
            $out[$setting->get('key')] = $setting->get('value');
        }
        break;

    case 'chunks':
        foreach ($modx->getCollection('modChunk') as $chunk) {
            $out[$chunk->get('name')] = $chunk->get('snippet');
        }
        break;

    case 'set-chunk': // name content
        $chunk = $modx->getObject('modChunk', array('name' => $args[0]));
        if (!$chunk) fail('No chunk ' . $args[0]);
        $chunk->set('snippet', $args[1]);
        $chunk->save();
        break;

    case 'plugin':
        $plugin = $modx->getObject('modPlugin', array('name' => 'FormHandler'));
        $out = array('id' => $plugin->get('id'), 'code' => $plugin->get('plugincode'), 'copies' => $modx->getCount('modPlugin', array('name' => 'FormHandler')),
            'events' => array_values(array_map(function ($e) { return $e->get('event'); }, $plugin->getMany('PluginEvents'))),
            'email_event' => $modx->getCount('modEvent', array('name' => 'OnFormHanderEmailRender')));
        break;

    case 'tvs':
        foreach ($modx->getCollection('modTemplateVar', array('name:LIKE' => 'fh_%')) as $tv) {
            $out[$tv->get('name')] = array('id' => $tv->get('id'), 'caption' => $tv->get('caption'));
        }
        break;

    case 'set-tv-caption': // name caption
        $tv = $modx->getObject('modTemplateVar', array('name' => $args[0]));
        $tv->set('caption', $args[1]);
        $tv->save();
        break;

    case 'page': // title alias [tv value ...]
        $template = $modx->getObject('modTemplate', array());
        $page = $modx->newObject('modResource');
        $page->fromArray(array('pagetitle' => $args[0], 'alias' => $args[1], 'uri' => $args[1], 'uri_override' => 1, 'published' => 1,
            'template' => $template->get('id'), 'context_key' => 'web', 'content' => 'PAGE ' . $args[0]));
        $page->save();
        foreach (array_chunk(array_slice($args, 2), 2) as $pair) {
            $tv = $modx->getObject('modTemplateVar', array('name' => $pair[0]));
            $link = $modx->newObject('modTemplateVarTemplate');
            $link->fromArray(array('tmplvarid' => $tv->get('id'), 'templateid' => $template->get('id')), '', true, true);
            $link->save();
            $tv->setValue($page->get('id'), $pair[1]);
            $tv->save();
        }
        $out['id'] = $page->get('id');
        break;

    case 'class-files': // where each class really loads from, in the order a page loads them
        include_once MODX_CORE_PATH . 'components/formhandler/vendor/autoload.php';
        foreach ($args as $class) {
            $out[$class] = class_exists($class) || interface_exists($class)
                ? str_replace(MODX_CORE_PATH, '', (new ReflectionClass($class))->getFileName()) : null;
        }
        break;

    default:
        fail('Unknown command ' . $command);
}
$modx->cacheManager->refresh();
echo "\nJSON:" . json_encode($out) . "\n";
