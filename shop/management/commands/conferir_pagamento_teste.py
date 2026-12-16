from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from customers.models import CustomerOrder
from shop import mercado_pago

from shop.mercado_pago import RESULTS


class Command(BaseCommand):
    help = "Confere somente um pedido de teste, sem autorizar cobrança ou entrega."

    def add_arguments(self, parser):
        parser.add_argument("reference", type=UUID)
        parser.add_argument("--payment-id", default="")

    def handle(self, *args, **kwargs):
        if not mercado_pago.configured():
            raise CommandError("Inicie pelo PowerShell com as credenciais de teste e a opção de teste habilitada.")
        order = CustomerOrder.objects.filter(reference=kwargs["reference"], checkout_backend="mp_test").first()
        if not order:
            raise CommandError("Pedido de teste não encontrado.")
        if order.payment_status == CustomerOrder.Payment.PAID:
            self.stdout.write("Este pedido de teste já está pago.")
            return
        try:
            result = mercado_pago.refresh_result(order, payment_id=kwargs["payment_id"])
        except mercado_pago.ProviderError:
            raise CommandError("O Mercado Pago não respondeu à consulta ou não reconheceu a conta de teste.") from None
        if result == "confirmed":
            self.stdout.write(self.style.SUCCESS("Pagamento de teste confirmado. Entrega não foi alterada."))
        else:
            self.stdout.write(RESULTS.get(result, RESULTS["not_found"]))
