<?php
return array(
    'name' => 'FormHandler',
    'namespace' => 'formhandler',
    'category' => 'Form Handler',
    'version' => '0.5.0',
    'release' => 'beta',
    // Checked by the MODX installer, which fetches Guzzle7 itself when it is missing
    // and refuses to install FormHandler when a requirement can't be met.
    'requires' => array(
        'php' => '>=7.3.0',
        'guzzle7' => '>=1.0.0-pl',
    ),
);
