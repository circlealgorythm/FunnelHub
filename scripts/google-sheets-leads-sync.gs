/**
 * Google Apps Script вебхук для 24/7 синхронизации статуса лидов ("Таргет" / "Спам")
 * из админки FunnelHub (bot.aisukam.ru) в Google Таблицу (вкладка "Лиды").
 *
 * Колонки вкладки "Лиды":
 * A — Дата и время
 * B — Имя
 * C — Телефон
 * D — ClientID Метрики
 * E — Статус (Таргет / Спам)
 * F — Статус отправки в Метрику (скрипт не перезаписывает эту колонку)
 *
 * Инструкция по установке (4 шага):
 * 1. Откройте Google Таблицу -> Расширения -> Apps Script -> вставьте этот код и сохраните.
 * 2. В настройках проекта Apps Script (шестерёнка -> Свойства скрипта) добавьте свойство:
 *    Имя: FUNNELHUB_SYNC_SECRET
 *    Значение: длинный случайный секрет (такой же укажите в .env FunnelHub).
 * 3. Нажмите "Начать развёртывание" -> "Новое развёртывание" -> Тип: "Веб-приложение":
 *    - Выполнять от имени: Меня (владельца таблицы)
 *    - У кого есть доступ: Все (Anyone)
 * 4. Скопируйте полученный URL (заканчивается на /exec) и добавьте в .env FunnelHub на VPS
 *    (и продублируйте в .env.recovery.template):
 *    GOOGLE_SHEETS_LEADS_WEBHOOK_URL=<URL>
 *    GOOGLE_SHEETS_LEADS_WEBHOOK_SECRET=<тот же секрет>
 *    GOOGLE_SHEETS_LEADS_SHEET_NAME=Лиды
 */

function jsonResponse(payload) {
  return ContentService.createTextOutput(JSON.stringify(payload)).setMimeType(
    ContentService.MimeType.JSON
  );
}

function extractLast10Digits(value) {
  var digits = String(value || '').replace(/\D+/g, '');
  if (digits.length >= 10) {
    return digits.slice(-10);
  }
  return '';
}

function cleanClientId(value) {
  return String(value || '').trim();
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    var expectedSecret =
      PropertiesService.getScriptProperties().getProperty('FUNNELHUB_SYNC_SECRET') || '';
    if (!expectedSecret) {
      return jsonResponse({ ok: false, error: 'FUNNELHUB_SYNC_SECRET is not configured' });
    }

    var rawBody = e && e.postData && e.postData.contents ? e.postData.contents : '';
    if (!rawBody) {
      return jsonResponse({ ok: false, error: 'Empty request body' });
    }

    var payload = JSON.parse(rawBody);
    if (String(payload.secret || '') !== expectedSecret) {
      return jsonResponse({ ok: false, error: 'Unauthorized' });
    }

    var sheetName = String(payload.sheet_name || 'Лиды').trim() || 'Лиды';
    var spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
    var sheet = spreadsheet.getSheetByName(sheetName);
    if (!sheet) {
      return jsonResponse({ ok: false, error: 'Sheet not found: ' + sheetName });
    }

    var targetPhone10 = extractLast10Digits(payload.phone_digits_10 || payload.phone);
    var targetClientId = cleanClientId(payload.metrika_client_id);
    var statusLabel = String(payload.status_label || '').trim();

    var lastRow = sheet.getLastRow();
    var matchedRow = -1;

    if (lastRow >= 2 && (targetPhone10 || targetClientId)) {
      var values = sheet.getRange(2, 1, lastRow - 1, 6).getDisplayValues();
      // Поиск снизу вверх: обновляем самую свежую строку лида
      for (var i = values.length - 1; i >= 0; i--) {
        var rowPhone10 = extractLast10Digits(values[i][2]);
        var rowClientId = cleanClientId(values[i][3]);
        var matchedByPhone = targetPhone10 && rowPhone10 && rowPhone10 === targetPhone10;
        var matchedByClientId =
          targetClientId && rowClientId && rowClientId === targetClientId;
        if (matchedByPhone || matchedByClientId) {
          matchedRow = i + 2;
          break;
        }
      }
    }

    if (matchedRow !== -1) {
      sheet.getRange(matchedRow, 5).setValue(statusLabel);
      if (targetClientId) {
        var existingClientId = cleanClientId(sheet.getRange(matchedRow, 4).getDisplayValue());
        if (!existingClientId) {
          sheet.getRange(matchedRow, 4).setValue("'" + targetClientId);
        }
      }
      return jsonResponse({ ok: true, action: 'updated', row: matchedRow });
    }

    var safeClientId = targetClientId ? ("'" + targetClientId) : '';
    var newRowValues = [
      String(payload.created_at_msk || ''),
      String(payload.name || ''),
      String(payload.phone || ''),
      safeClientId,
      statusLabel,
      '',
    ];
    sheet.appendRow(newRowValues);
    var newRowIndex = sheet.getLastRow();
    var validationRule = SpreadsheetApp.newDataValidation()
      .requireValueInList(['Таргет', 'Спам'], true)
      .build();
    sheet.getRange(newRowIndex, 5).setDataValidation(validationRule);

    return jsonResponse({ ok: true, action: 'appended', row: newRowIndex });
  } catch (err) {
    return jsonResponse({ ok: false, error: String(err && err.message ? err.message : err) });
  } finally {
    lock.releaseLock();
  }
}
