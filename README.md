# FormHandler

Plugin runs on every page render, checks for a `$_POST` variable of `formhandler` if this is set, it will then check for `email_address` and use system and template variables to decide what to do with it.

## Two-Step Form Submissions

Set a `$_POST` variable of `fh_2step` to 1 (first step) on the inital submission, and then set it to 2 (second step) on the final submission.

the `from_page` variable on step one will be used for inital TV values, but the `from_page` variable on step two will override them.

## Storing Variables in PHP SESSION

Add the submitted form data to the PHP SESSION. Add `fh_store_in_session` tv to the page which the `from_page` is pointing to. They will be stored in `$_SESSION['fh_data']`.

## Storing Variables in CM

Add the variables to the `fh_cm_variables_to_store` tv on the page which the `from_page` varible is pointing to. These values will be stored in CM as Text fields.

You may create the field in Campaign Monitor field (note the name must match the field name exactly) and the created field type will be used instead of the basic text field type

## Selecting send to address based on form value

Add a `Email Destination` input type to the form containing all your options

## Selecting mail send service

System setting for `formhandler.default_send_type` defines which email send method is used by default

### CampaignMonitor Transactional Emails

All form fields are passed to CampaignMonitor along with a new `content` field which is formatted HTML of all fields

## Custom HTML Email Handling

`OnFormHanderEmailRender` system event is fired before sending email's, this event passes a referance to `$email_handler` which contains three useful vars:

- `$email_handler->fields`: array of filds passed from form (have been processed already)
- `$email_handler->rendered_html`: contents of HTML which is going to be sent, you can modify this to send somthing different
- `$email_handler->rendered_text_only`: plain text version of email, you can modify this to send somthing different

## Requirements

- MODX Revolution 2.8 (tested on 2.8.10)
- PHP 7.3 or newer (tested on 7.3, 7.4 and 8.2)
- The Guzzle7 extra (UpgradeMODX uses it too)

## Errors

- If the enquiry email can't be sent, the visitor is told to phone or email instead.
- If the email was sent and only the Campaign Monitor contact fails, the visitor reaches the thank-you page as usual.
- If a page has email switched off and the contact can't be added, the visitor is told too.
- If attached files are over the server's limit (`post_max_size`), the visitor is asked to send smaller ones.

All of these are recorded in the MODX error log, without the form's contents. Look for `[FormHandler]`.

## Installing or upgrading

Install the Guzzle7 extra first if the site doesn't have it: MODX refuses to install FormHandler without it. On a site running FormHandler 0.4, upgrade FormHandler straight afterwards, because Guzzle7 breaks 0.4's Postmark emails.

In the MODX manager go to Extras > Installer, open the arrow beside Download Extras, choose "Upload a package" and pick the `.transport.zip` file. Then install it from the list. Upgrades keep the site's settings, chunks and template variables, and replace the FormHandler plugin's code. A disabled plugin stays disabled.

### Going back to the older version

Back up the site's files and database before upgrading. To go back, restore that backup, or right-click FormHandler in the Installer, choose Uninstall and pick the option that restores what was there before. That works only if this version was installed once: installing it a second time replaces the saved copy. Two unused chunks stay behind, `fh_text_email_template` and `fh_text_field_template`.

Don't use Remove, or Uninstall with its default option. Both delete FormHandler's files and leave its plugin on, so every form is refused.

Version 0.4.1's Postmark emails don't work while Guzzle7 is installed.

## Limits

- Only Campaign Monitor emails carry attached files. Postmark and SMTP emails leave them out.

## Building a package

GitHub Actions builds and tests a package on every push to `develop` or a `feature/` branch. Download `formhandler-package` from the run's page.

To build one by hand, with PHP 7.3 or newer, Composer and any MODX 2.8 site:

```
composer install --no-dev --optimize-autoloader
php _build/build.php /path/to/modx
```

The version number is in `_build/build.config.php`.

Author: Jason Carney (jaycarney), Jonathan Haslett (jonathanhaslett), Aayush Sapkota (aayushsapkota)

Copyright 2015 - 2026

Official Documentation: https://github.com/DashMedia/formhandler
