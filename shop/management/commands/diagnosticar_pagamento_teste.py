"""Read-only, redacted diagnostics for a single local Mercado Pago test order."""
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.views.decorators.debug import sensitive_variables

from customers.models import CustomerOrder
from shop import mercado_pago as mp


class Command(BaseCommand):
    help = "Diagnostica um pedido de teste sem salvar, cobrar, estornar ou entregar."

    def add_arguments(self, parser):
        parser.add_argument("reference", type=UUID)

    @sensitive_variables("payment")
    def handle(self, *args, **options):
        order = CustomerOrder.objects.filter(
            reference=options["reference"], checkout_backend="mp_test",
        ).first()
        if order is None or not order.provider_preference:
            raise CommandError("Pedido de teste sem preferencia vinculada.")
        try:
            seller = mp._verified_seller()
        except mp.ProviderError:
            raise CommandError("Conta vendedora de teste indisponivel nesta sessao.") from None

        candidates = {}
        succeeded = False
        for search, linked in ((lambda: mp._search_ids(order), False),
                               (lambda: mp._merchant_ids(order, seller), True)):
            try:
                for pid in search():
                    if pid in candidates or len(candidates) < 6:
                        candidates[pid] = candidates.get(pid, False) or linked
                succeeded = True
            except mp.ProviderError:
                continue
        if not succeeded:
            raise CommandError("As duas buscas do Mercado Pago falharam.")

        found = False
        failed = False
        for pid, linked in candidates.items():
            try:
                payment = mp._api("/v1/payments/" + pid)
            except mp.ProviderError:
                failed = True
                continue
            reason = mp._payment_mismatch(payment, order, seller, pid, linked_by_preference=linked)
            if reason in {"seller_or_id", "reference"}:
                continue
            found = True
            live = payment.get("live_mode")
            mode = "teste" if live is False else "producao" if live is True else "nao informado"
            status = payment.get("status")
            accredited = status == "approved" and payment.get("status_detail") == "accredited"
            approval = "sim" if accredited else "nao"
            self.stdout.write(f"Operacao {pid} | aprovada e creditada: {approval} | modo informado: {mode} | validacao: {reason or 'ok'}")
        if not found:
            self.stdout.write("Nao foi possivel detalhar os resultados da busca." if failed else "Nenhuma operacao vinculada foi encontrada.")
