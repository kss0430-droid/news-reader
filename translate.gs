// Google Apps Script (script.google.com) 에 붙여 넣고 "웹 앱"으로 배포하세요.
// 영어 제목을 줄바꿈으로 묶어 받아 한국어로 번역해 돌려줍니다.
function doPost(e) {
  var lines = JSON.parse(e.postData.contents).text.split('\n').slice(0, 50);
  var translated = lines.map(function (line) {
    return LanguageApp.translate(line, 'en', 'ko');
  });
  return ContentService.createTextOutput(JSON.stringify({ text: translated.join('\n') }))
    .setMimeType(ContentService.MimeType.JSON);
}
