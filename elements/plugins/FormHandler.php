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
                // Stop here, or MODX goes on to show the thank-you page for an enquiry that wasn't sent
                http_response_code(400);
                header('Content-Type: text/html; charset=UTF-8');
                exit('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Form not sent</title></head>'
                    .'<body><p>Your form was not sent, because the email address does not look right. Please go back, check it and send the form again.</p></body></html>');
            }
        }
        break;
}
