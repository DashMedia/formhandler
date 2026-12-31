<?php
/**
 * Builds the MODX transport package.
 *
 *   composer install --no-dev --optimize-autoloader
 *   php _build/build.php /path/to/a/modx/site
 *
 * Any MODX 2.8 site will do. It only supplies the packaging classes and is not changed.
 * The package is written to _packages/.
 */
if (PHP_SAPI !== 'cli') {
    exit(1);
}

$root = dirname(__DIR__) . '/';
$config = require __DIR__ . '/build.config.php';
$namespace = $config['namespace'];

$site = isset($argv[1]) ? rtrim($argv[1], '/') . '/' : '';
if (!is_file($site . 'config.core.php')) {
    fwrite(STDERR, "Usage: php _build/build.php /path/to/a/modx/site\n");
    exit(1);
}
if (!is_file($root . 'vendor/autoload.php')) {
    fwrite(STDERR, "Run composer install --no-dev --optimize-autoloader first.\n");
    exit(1);
}
if (is_dir($root . 'vendor/guzzlehttp')) {
    fwrite(STDERR, "vendor/ contains its own Guzzle. FormHandler must use the site's Guzzle7 extra.\n");
    exit(1);
}

require_once $site . 'config.core.php';
require_once MODX_CORE_PATH . 'model/modx/modx.class.php';
$modx = new modX();
$modx->initialize('mgr');
$modx->setLogLevel(modX::LOG_LEVEL_WARN);
$modx->setLogTarget('ECHO');

/* Copy only what a site needs */
$stage = sys_get_temp_dir() . '/formhandler-build-' . getmypid() . '/';
$source = $stage . $namespace;
mkdir($source, 0755, true);
foreach (array('LICENSE', 'README.md', 'docs', 'lexicon', 'lib', 'vendor') as $item) {
    $modx->getCacheManager();
    $from = $root . $item;
    $ok = is_dir($from)
        ? $modx->cacheManager->copyTree($from, $source . '/' . $item)
        : $modx->cacheManager->copyFile($from, $source . '/' . $item);
    if (!$ok) {
        fwrite(STDERR, "Could not copy {$item}\n");
        exit(1);
    }
}
/* The libraries' own tests and sample scripts have no business on a website */
foreach (glob($source . '/vendor/*/*/{tests,samples}', GLOB_BRACE | GLOB_ONLYDIR) as $path) {
    $modx->cacheManager->deleteTree($path . '/', array('deleteTop' => true, 'skipDirs' => false, 'extensions' => array()));
}
$shipped = array('libraries' => array(), 'autoloader' => array());
foreach (glob($root . 'vendor/*/*', GLOB_ONLYDIR) as $path) {
    $shipped['libraries'][] = substr($path, strlen($root . 'vendor/'));
}
/* Lets the clean-up step prove the new autoloader arrived before it deletes anything */
foreach (array_merge(array($source . '/vendor/autoload.php'), glob($source . '/vendor/composer/*.php')) as $file) {
    $shipped['autoloader'][substr($file, strlen($source) + 1)] = sha1_file($file);
}
file_put_contents($source . '/libraries.json', json_encode($shipped));

$modx->loadClass('transport.modPackageBuilder', '', false, true);
$builder = new modPackageBuilder($modx);
$builder->directory = $root . '_packages/';
if (!is_dir($builder->directory)) {
    mkdir($builder->directory, 0755, true);
}
$builder->createPackage($namespace, $config['version'], $config['release']);
$builder->registerNamespace($namespace, false, true, '{core_path}components/' . $namespace . '/');

/* Elements */
$category = $modx->newObject('modCategory');
$category->set('category', $config['category']);

$chunks = array();
foreach (glob($root . 'elements/chunks/*.tpl') as $file) {
    $content = file_get_contents($file);
    $description = preg_match('/^@description (.*)$/m', $content, $match) ? $match[1] : '';
    $chunk = $modx->newObject('modChunk');
    $chunk->fromArray(array(
        'name' => basename($file, '.tpl'),
        'description' => $description,
        'snippet' => preg_replace('/^<!--.*?-->\s*/s', '', $content),
    ));
    $chunks[] = $chunk;
}
$category->addMany($chunks, 'Chunks');

$tvs = array();
foreach (glob($root . 'elements/tvs/*.php') as $file) {
    $tv = $modx->newObject('modTemplateVar');
    $tv->fromArray(array_filter(include $file, function ($value) {
        return $value !== '';
    }));
    $tvs[] = $tv;
}
$category->addMany($tvs, 'TemplateVars');

$code = file_get_contents($root . 'elements/plugins/FormHandler.php');
$plugin = $modx->newObject('modPlugin');
$plugin->fromArray(array(
    'name' => 'FormHandler',
    'description' => "\$_POST['fh_2step'] must be set to '1' on the first step and '2' on the second step",
    'plugincode' => trim(preg_replace('/^<\?php/', '', $code)),
));
$event = $modx->newObject('modPluginEvent');
$event->fromArray(array('event' => 'OnWebPageInit', 'priority' => 0, 'propertyset' => 0), '', true, true);
$events = array($event);
$plugin->addMany($events, 'PluginEvents');
$plugins = array($plugin);
$category->addMany($plugins, 'Plugins');

/* Upgrades replace the plugin's code, and leave the chunks and TVs a site may have edited alone */
$keepExisting = array(
    xPDOTransport::PRESERVE_KEYS => false,
    xPDOTransport::UPDATE_OBJECT => false,
    xPDOTransport::UNIQUE_KEY => 'name',
);
$vehicle = $builder->createVehicle($category, array(
    xPDOTransport::PRESERVE_KEYS => false,
    xPDOTransport::UPDATE_OBJECT => false,
    xPDOTransport::UNIQUE_KEY => 'category',
    xPDOTransport::ABORT_INSTALL_ON_VEHICLE_FAIL => true,
    xPDOTransport::RELATED_OBJECTS => true,
    xPDOTransport::RELATED_OBJECT_ATTRIBUTES => array(
        'Chunks' => $keepExisting,
        'TemplateVars' => $keepExisting,
        'Plugins' => array(
            xPDOTransport::PRESERVE_KEYS => false,
            xPDOTransport::UPDATE_OBJECT => true,
            xPDOTransport::UNIQUE_KEY => 'name',
            xPDOTransport::RELATED_OBJECTS => true,
            xPDOTransport::RELATED_OBJECT_ATTRIBUTES => array(
                'PluginEvents' => array(
                    xPDOTransport::PRESERVE_KEYS => true,
                    xPDOTransport::UPDATE_OBJECT => false,
                    xPDOTransport::UNIQUE_KEY => array('pluginid', 'event'),
                ),
            ),
        ),
    ),
));
$vehicle->validate('php', array('source' => __DIR__ . '/validators/before_install.php'));
$vehicle->resolve('file', array(
    'source' => $source,
    'target' => "return MODX_CORE_PATH . 'components/';",
));
$vehicle->resolve('php', array('source' => __DIR__ . '/resolvers/after_install.php'));
$builder->putVehicle($vehicle);

/* The event other plugins use to change the email before it is sent */
$event = $modx->newObject('modEvent');
$event->fromArray(array('name' => 'OnFormHanderEmailRender', 'service' => 1, 'groupname' => 'FormHandler'), '', true, true);
$builder->putVehicle($builder->createVehicle($event, array(
    xPDOTransport::PRESERVE_KEYS => true,
    xPDOTransport::UPDATE_OBJECT => false,
    xPDOTransport::UNIQUE_KEY => 'name',
)));

/* Settings: an upgrade never changes a site's own values */
$settings = include $root . '_build/settings.php';
foreach ($settings as $fields) {
    $setting = $modx->newObject('modSystemSetting');
    $setting->fromArray($fields, '', true, true);
    $builder->putVehicle($builder->createVehicle($setting, array(
        xPDOTransport::PRESERVE_KEYS => true,
        xPDOTransport::UPDATE_OBJECT => false,
        xPDOTransport::UNIQUE_KEY => 'key',
    )));
}
$setting = $modx->newObject('modSystemSetting');
$setting->fromArray(array(
    'key' => 'formhandler.version',
    'value' => $config['version'],
    'xtype' => 'textfield',
    'namespace' => $namespace,
    'area' => 'formhandler:default',
), '', true, true);
$builder->putVehicle($builder->createVehicle($setting, array(
    xPDOTransport::PRESERVE_KEYS => true,
    xPDOTransport::UPDATE_OBJECT => true,
    xPDOTransport::UNIQUE_KEY => 'key',
)));

$builder->setPackageAttributes(array(
    'license' => file_get_contents($root . 'docs/license.txt'),
    'readme' => file_get_contents($root . 'README.md'),
    'changelog' => file_get_contents($root . 'docs/changelog.txt'),
    'requires' => $config['requires'],
));

$built = $builder->pack();
$modx->cacheManager->deleteTree($stage, array('deleteTop' => true, 'skipDirs' => false, 'extensions' => array()));
if (!$built) {
    fwrite(STDERR, "The package could not be built.\n");
    exit(1);
}
echo $builder->directory . $builder->getSignature() . ".transport.zip\n";
