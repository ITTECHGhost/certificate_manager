/**
 * Google Apps Script for the student ID Google Form (paste it in the FORM's script editor:
 * Form -> ⋮ -> Script editor). It renames each uploaded photo in Drive to
 *   <student email>_<yyyyMMdd-HHmmss>.<ext>
 * so «هويات الطلبة» matches the photo by email (sure match) instead of guessing by upload time.
 *
 * Needs: Form settings -> Responses -> "Collect email addresses" ON.
 * Setup once:
 *   1. Paste this file, save, run renameAllResponses() once (allow Drive access when asked).
 *      It renames the photos of the answers already received.
 *   2. Triggers (clock icon) -> Add trigger -> onPhotoFormSubmit, From form, On form submit.
 * Then download the photos zip from Drive as before.
 * Nothing leaves Google: it only renames the files the form already stored.
 */

function onPhotoFormSubmit(e) {
  renameResponsePhotos_(e.response);
}

function renameAllResponses() {
  var responses = FormApp.getActiveForm().getResponses();
  for (var i = 0; i < responses.length; i++) {
    renameResponsePhotos_(responses[i]);
  }
}

function renameResponsePhotos_(response) {
  var email = (response.getRespondentEmail() || '').trim().toLowerCase();
  if (!email) return;  // form does not collect emails: leave the names as they are
  var stamp = Utilities.formatDate(response.getTimestamp(), Session.getScriptTimeZone(), 'yyyyMMdd-HHmmss');
  var items = response.getItemResponses();
  for (var i = 0; i < items.length; i++) {
    if (items[i].getItem().getType() !== FormApp.ItemType.FILE_UPLOAD) continue;
    var ids = items[i].getResponse() || [];
    for (var j = 0; j < ids.length; j++) {
      var file = DriveApp.getFileById(ids[j]);
      var name = file.getName();
      var dot = name.lastIndexOf('.');
      var ext = dot >= 0 ? name.substring(dot) : '.jpg';
      var extra = ids.length > 1 ? '_' + (j + 1) : '';
      var wanted = email + '_' + stamp + extra + ext;
      if (name !== wanted) file.setName(wanted);
    }
  }
}
