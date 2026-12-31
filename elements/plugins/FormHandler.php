<?php
/**
 * @name FormHandler
 * @description $_POST['fh_2step'] must be set to '1' on the first step and '2' on the second step
 * @PluginEvents OnWebPageInit
 */

$core_path = $modx->getOption('formhandler.core_path', null, MODX_CORE_PATH.'components/formhandler/');
include_once $core_path .'vendor/autoload.php';
switch ($modx->event->name) {

    case 'OnWebPageInit':
        if(isset($_POST['formhandler'])){
            $form_processor = new Form_Processor($modx);

            if(isset($_POST['fh_2step'])){
                if($_POST['fh_2step'] == 2){
                    // value set to step 2
                    $form_processor->two_step_complete(true);
                }
                if($_POST['fh_2step'] == 1){
                    // value set to step 1
                    $form_processor->two_step_complete(false);
                }
            }

            if($form_processor->validate()){
                //validation passed, continue to email/subscribe
                $form_processor->process();
            } else {
                echo "invalid input";
                $modx->log(modX::LOG_LEVEL_ERROR, '[FormHandler] Form validation failed, nothing was sent.');
            }
        }
        break;
}
