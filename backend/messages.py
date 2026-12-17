"""All user-facing texts (API error messages and SMS), in Turkish, in one place.

SMS texts deliberately avoid Turkish-specific letters (ı, ş, ğ, ü, ö, ç, İ):
a single such letter switches the whole SMS to Unicode encoding, which cuts a
segment from 160 to 70 characters and roughly doubles the cost per message.
API messages are shown on screen, so they use proper Turkish.
"""

# ---------- booking: API errors ----------
BOOKING_NOT_FOUND = "Randevu bulunamadı."
STAFF_NOT_FOUND = "Seçilen uzman bulunamadı."
PROCEDURE_NOT_FOUND = "Seçilen işlem bulunamadı."
PROCEDURE_ALREADY_ASSIGNED = "Bu işlem zaten bu personele atanmış: {procedure}"
SLOT_TAKEN = "Bu saat dolu. Lütfen başka bir saat seçin."
CALENDAR_BUSY = "Bu saat personelin takviminde dolu. Lütfen başka bir saat seçin."
TIME_IN_PAST = "Geçmiş bir saat için randevu alınamaz."
TOO_FAR_AHEAD = "Randevular en fazla {days} gün sonrası için alınabilir."
OUTSIDE_WORKING_HOURS = "Seçilen saat çalışma saatleri dışında veya geçersiz."
BOOKING_ALREADY_STARTED = "Başlamış veya geçmiş bir randevu üzerinde değişiklik yapılamaz."
ACTION_NOT_ALLOWED_FOR_STATUS = "Bu işlem, durumu “{status}” olan bir randevu için yapılamaz."
NO_ELIGIBLE_STAFF = "Bu işlem için uygun uzmanımız bulunmamaktadır."
INVALID_PHONE = "Lütfen geçerli bir cep telefonu numarası girin (5XX XXX XX XX)."

STATUS_LABELS = {
    "pending": "onay bekliyor",
    "confirmed": "onaylandı",
    "rejected": "reddedildi",
    "cancelled": "iptal edildi",
}

# ---------- auth / staff: API errors ----------
INVALID_CREDENTIALS = "Kullanıcı adı veya parola hatalı."
INVALID_TOKEN = "Oturumunuz geçersiz veya süresi dolmuş. Lütfen tekrar giriş yapın."
ADMIN_REQUIRED = "Bu işlem için yönetici yetkisi gerekiyor."
OWN_PROFILE_ONLY = "Yalnızca kendi profilinize erişebilirsiniz."
CANNOT_CHANGE_OWN_ROLE = "Kendi rolünüzü değiştiremezsiniz."
CANNOT_DELETE_SELF = "Kendi hesabınızı silemezsiniz."
CANNOT_DEACTIVATE_SELF = "Kendi hesabınızı pasif hale getiremezsiniz."
USERNAME_TAKEN = "“{username}” kullanıcı adı zaten kullanılıyor."
WRONG_CURRENT_PASSWORD = "Mevcut parola hatalı."
SAME_AS_OLD_PASSWORD = "Yeni parola mevcut parolanızla aynı olamaz."
STAFF_HAS_BOOKINGS = (
    "Bu personele ait randevu kayıtları olduğu için silinemez. "
    "Bunun yerine personeli pasif hale getirebilirsiniz."
)

# ---------- SMS (ASCII only, see note above) ----------
SMS_REQUEST_RECEIVED = (
    "Randevu talebiniz alinmistir. Onaylandiginda SMS ile bilgilendirileceksiniz. "
    "Talebinizi iptal etmek icin: {link}"
)
SMS_RESCHEDULE_RECEIVED = (
    "Randevu degisiklik talebiniz alinmistir. Onaylandiginda SMS ile bilgilendirileceksiniz. "
    "Iptal etmek icin: {link}"
)
SMS_CONFIRMED = (
    "Randevunuz onaylanmistir: {when}. "
    "Degistirmek veya iptal etmek icin: {link}"
)
SMS_REJECTED = "Uzgunuz, randevu talebiniz onaylanamamistir."
SMS_REJECTED_REASON = " Aciklama: {reason}"
SMS_CANCELLED = "Randevunuz iptal edilmistir."
