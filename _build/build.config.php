<?php
return array(
    'name' => 'FormHandler',
    'namespace' => 'formhandler',
    'category' => 'Form Handler',
    'version' => '0.5.0',
    'release' => 'beta',
    // The MODX installer refuses to install FormHandler until these are met.
    'requires' => array(
        'php' => '>=7.3.0',
        'guzzle7' => '>=1.0.0-pl',
    ),
);
