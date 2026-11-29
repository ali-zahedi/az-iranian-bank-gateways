from django.db import models
from django.utils.translation import gettext_lazy as _


class BankType(models.TextChoices):
    BMI = "BMI", _("BMI")
    SEP = "SEP", _("SEP")
    ZARINPAL = "ZARINPAL", _("Zarinpal")
    ZIBAL = "ZIBAL", _("Zibal")
    BAHAMTA = "BAHAMTA", _("Bahamta")
    MELLAT = "MELLAT", _("Mellat")
    IRANDARGAH = "IRANDARGAH", _("IranDargah")
    ASANPARDAKHT = "ASANPARDAKHT", _("AsanPardakht")
    PARSIAN = "PARSIAN", _("Parsian")
    PASARGAD = "PASARGAD", _("Pasargad")
    IRANKISH = "IRANKISH", _("Irankish")
    SEPEHR = "SEPEHR", _("Sepehr")
    PNA = "PNA", _("Pna")
    PAYPING = "PAYPING", _("Payping")
    VANDAR = "VANDAR", _("Vandar")
    NEXTPAY = "NEXTPAY", _("Nextpay")
    JIBIT = "JIBIT", _("Jibit")
    AQAYEPARDAKHT = "AQAYEPARDAKHT", _("Aqayepardakht")
    ATIPAY = "ATIPAY", _("Atipay")
    DARACARD = "DARACARD", _("Daracard")
    FANAVACARD = "FANAVACARD", _("Fanavacard")
    GOOYAPAY = "GOOYAPAY", _("Gooyapay")
    MINIPAY = "MINIPAY", _("Minipay")
    NOVINOPAY = "NOVINOPAY", _("Novinopay")
    OMIDPAY = "OMIDPAY", _("Omidpay")
    PANAPAL = "PANAPAL", _("Panapal")
    PARSPAL = "PARSPAL", _("Parspal")
    PAYFA = "PAYFA", _("Payfa")
    PAYSTAR = "PAYSTAR", _("Paystar")
    POOLAM = "POOLAM", _("Poolam")
    RAYANPAY = "RAYANPAY", _("Rayanpay")
    REFAH = "REFAH", _("Refah")
    SAMAN = "SAMAN", _("Saman")
    SEPORDEH = "SEPORDEH", _("Sepordeh")
    SHEPA = "SHEPA", _("Shepa")
    SIZPAY = "SIZPAY", _("Sizpay")
    TOMAN = "TOMAN", _("Toman")
    AZKI = "AZKI", _("Azki")
    BAJET = "BAJET", _("Bajet")
    DIGIFY = "DIGIFY", _("Digify")
    DIGIPAY = "DIGIPAY", _("Digipay")
    ETEBARINO = "ETEBARINO", _("Etebarino")
    SNAPPPAY = "SNAPPPAY", _("SnappPay")
    TOROBPAY = "TOROBPAY", _("TorobPay")
    BITPAY = "BITPAY", _("Bitpay")
    CRYPTOMUS = "CRYPTOMUS", _("Cryptomus")
    PAYPAL = "PAYPAL", _("Paypal")
    SKRILL = "SKRILL", _("Skrill")
    STRIPE = "STRIPE", _("Stripe")
    XENDIT = "XENDIT", _("Xendit")
    YEKPAY = "YEKPAY", _("Yekpay")


class CurrencyEnum(models.TextChoices):
    IRR = "IRR", _("Rial")
    IRT = "IRT", _("Toman")

    @classmethod
    def rial_to_toman(cls, amount):
        return amount / 10

    @classmethod
    def toman_to_rial(cls, amount):
        return amount * 10


class PaymentStatus(models.TextChoices):
    WAITING = "WAITING", _("Waiting")
    REDIRECT_TO_BANK = "REDIRECT_TO_BANK", _("Redirect to bank")
    RETURN_FROM_BANK = "RETURN_FROM_BANK", _("Return from bank")
    CANCEL_BY_USER = "CANCEL_BY_USER", _("Cancel by user")
    EXPIRE_GATEWAY_TOKEN = "EXPIRE_GATEWAY_TOKEN", _("Expire gateway token")
    EXPIRE_VERIFY_PAYMENT = "EXPIRE_VERIFY_PAYMENT", _("Expire verify payment")
    COMPLETE = "COMPLETE", _("Complete")
    ERROR = "ERROR", _("Unknown error acquired")
