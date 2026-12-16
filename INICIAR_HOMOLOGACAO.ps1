$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$names = 'LGZ_MP_ORDERS_TEST_ENABLED','LGZ_MP_ORDERS_TEST_SELLER_ID','LGZ_MP_ORDERS_TEST_ACCESS_TOKEN','LGZ_MP_LIVE_ENABLED','LGZ_MP_TEST_ENABLED'
$saved = @{}
foreach ($name in $names) { $saved[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
try {
    $seller = Read-Host 'User ID da conta VENDEDORA DE TESTE'
    if ($seller -notmatch '^[1-9][0-9]{0,19}$') { throw 'O User ID deve conter apenas numeros.' }
    $secure = Read-Host 'Access Token da aplicacao de teste (entrada oculta)' -AsSecureString
    $token = [System.Net.NetworkCredential]::new('', $secure).Password
    if ($token -notmatch '^(TEST|APP_USR)-[a-zA-Z0-9-]{16,300}$') { throw 'Access Token em formato inesperado.' }
    $env:LGZ_MP_ORDERS_TEST_ENABLED = '1'
    $env:LGZ_MP_ORDERS_TEST_SELLER_ID = $seller
    $env:LGZ_MP_ORDERS_TEST_ACCESS_TOKEN = $token
    $env:LGZ_MP_LIVE_ENABLED = '0'
    $env:LGZ_MP_TEST_ENABLED = '0'
    Remove-Variable token
    $preflight = 'from shop.mercado_pago_orders import _verified_seller; _verified_seller(); print("Conta vendedora de teste confirmada.")'
    & '.\.venv\Scripts\python.exe' -B manage.py shell -c $preflight
    if ($LASTEXITCODE -ne 0) { throw 'O Mercado Pago nao reconheceu esta credencial como pertencente a conta vendedora de teste. A loja nao foi iniciada.' }
    & '.\INICIAR_LOJA.cmd'
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$saved[$name],'Process') }
    if ($null -ne $secure) { $secure.Dispose() }
    Pop-Location
}
