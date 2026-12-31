<?php


class CampaignMonitor_Send implements Email_Send
{
	private $files = array();
	public function __construct($modx)
	{
		$this->modx = $modx;
	}
	public function setTemplateId($templateId){
		$this->templateId = $templateId;
	}
	public function setSubject($subject){
		$this->subject = $subject;
	}
	public function setFields($fields){
		$this->fields = $fields;
	}
	private function setFiles(){
		foreach ($_FILES as $file) {
			// a field that takes several files (name="photos[]") holds a list of each value
			foreach ((array) $file['tmp_name'] as $i => $tmp_name) {
				if(!is_string($tmp_name) || !is_uploaded_file($tmp_name) || !filesize($tmp_name)){
					continue; // no file chosen, an empty file, or not an upload
				}
				$this->files[] = array(
					'Content'=> base64_encode(file_get_contents($tmp_name)),
					'Name'=> is_array($file['name']) ? $file['name'][$i] : $file['name'],
					'Type'=> is_array($file['type']) ? $file['type'][$i] : $file['type']
				);
			}
		}
	}
	public function setHtmlContent($content){
		$this->rendered_html = $content;
	}
	public function setPlainContent($content){
		$this->rendered_text_only = $content;
	}
	public function send($to, $from)
	{

		$auth = $this->modx->getOption('formhandler.cm_api_key', null, null);
		$templateId = $this->templateId;
		$cm_transactional_send = new CS_REST_Transactional_SmartEmail($templateId, $auth);

		$email_handler = $this;
		$this->modx->invokeEvent('OnFormHanderEmailRender', array(
			'email_handler'=> $email_handler
			));

		$data = $this->fields;
		$data['content'] = $this->rendered_html;

		if(!empty($this->subject)){
			$data['email_subject'] = $this->subject;
		}

		$message = array(
			'To' => $to,
			'Data' => $data
			);

		$this->setFiles();

		if(!empty($this->files)){
			$message['Attachments'] = $this->files;
		}

		// 'Unchanged' keeps any tracking preference Campaign Monitor already holds
		$result = $cm_transactional_send->send($message, 'Unchanged');
		if(!is_array($result->response)){
			throw new Exception('Campaign Monitor email: '.CM_API::describe_error($result));
		}
		if($result->response[0]->Status != 'Accepted'){
			throw new Exception('Campaign Monitor email: status '.$result->response[0]->Status);
		}
	}
}
