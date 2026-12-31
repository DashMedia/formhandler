<?php
/**
 * @name FormHandler
 * @description $_POST['fh_2step'] must be set to '1' on the first step and '2' on the second step
 * @PluginEvents OnWebPageInit
 */

$core_path = $modx->getOption('formhandler.core_path', null, MODX_CORE_PATH.'components/formhandler/');
$fh_ready = is_file($core_path .'vendor/autoload.php');
if($fh_ready){
    include_once $core_path .'vendor/autoload.php';
}

switch ($modx->event->name) {

    case 'OnWebPageInit':
        // PHP throws away everything in a form that is over the server's size limit
        $fh_limit = trim(ini_get('post_max_size'));
        $fh_units = array('k' => 1024, 'm' => 1048576, 'g' => 1073741824);
        $fh_unit = strtolower(substr($fh_limit, -1));
        $fh_limit = (int) $fh_limit * (isset($fh_units[$fh_unit]) ? $fh_units[$fh_unit] : 1);
        $fh_too_large = isset($_SERVER['REQUEST_METHOD'], $_SERVER['CONTENT_TYPE'], $_SERVER['CONTENT_LENGTH'])
            && $_SERVER['REQUEST_METHOD'] === 'POST'
            && stripos($_SERVER['CONTENT_TYPE'], 'multipart/form-data') === 0
            && $fh_limit > 0 && $_SERVER['CONTENT_LENGTH'] > $fh_limit && empty($_POST) && empty($_FILES);

        if($fh_too_large || isset($_POST['formhandler'])){
            // Tell the visitor and stop. Otherwise MODX goes on to show the thank-you page
            // for an enquiry that wasn't sent.
            $fh_not_sent = function($status, $message){
                http_response_code($status);
                header('Content-Type: text/html; charset=UTF-8');
                exit('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Form not sent</title></head>'
                    .'<body><h1>Your form was not sent</h1><p>'.$message.'</p></body></html>');
            };
            $fh_try_another_way = 'Sorry, something went wrong at our end. Please phone or email us instead.';

            if($fh_too_large){
                $modx->log(modX::LOG_LEVEL_ERROR, '[FormHandler] Enquiry not sent: the form was larger than the server allows (post_max_size is '.ini_get('post_max_size').').');
                $fh_not_sent(413, 'The attached files are too large. Please go back and send smaller ones, or phone or email us instead.');
            }
            if(!$fh_ready){
                $modx->log(modX::LOG_LEVEL_ERROR, '[FormHandler] Enquiry not sent: the files in '.$core_path.' are missing.');
                $fh_not_sent(500, $fh_try_another_way);
            }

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

            if(!$form_processor->validate()){
                $fh_not_sent(400, 'The email address does not look right. Please go back, check it and send the form again.');
            }
            // redirects to the thank-you page when all is well
            if($form_processor->process() === false){
                $fh_not_sent(500, $fh_try_another_way);
            }
        }
        break;
}
