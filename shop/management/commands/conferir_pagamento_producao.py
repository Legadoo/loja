from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from shop.mercado_pago_live import LivePaymentError, confirm_payment


class Command(BaseCommand):
    help = "Confirma um pagamento de produção existente. Não cobra, estorna nem entrega."

    def add_arguments(self, parser):
        parser.add_argument("reference", type=UUID)
        parser.add_argument("payment_id")

    def handle(self, *args, **options):
        try:
            result = confirm_payment(options["reference"], options["payment_id"])
        except LivePaymentError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(
            "Pagamento real confirmado; nenhuma entrega executada."
            if result == "confirmed" else "Pagamento já confirmado para este pedido."
        )
