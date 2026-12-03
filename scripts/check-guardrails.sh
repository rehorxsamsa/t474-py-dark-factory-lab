#!/bin/sh
# Ověří guardrails běžící továrny proti skutečným kontejnerům (docker inspect):
#  - žádný kontejner nemá připojený Docker socket,
#  - kontejnery agentů běží bez root práv, s read-only rootfs, bez capabilities
#    a s no-new-privileges, s limity paměti a počtu procesů,
#  - API klíč vidí jen factory, worker a agent-runner,
#  - agenti, sandbox a staging jsou jen v interní síti (bez přístupu ven).
# Použití (z kořene projektu, továrna běží):  sh scripts/check-guardrails.sh
set -u

PROJECT="t474-py-dark-factory-lab"
HARDENED="agent-sandbox-t474 agent-runner-t474 staging-t474 egress-t474 ci-t474"
INTERNAL_ONLY="agent-sandbox-t474 agent-runner-t474 staging-t474 ci-t474 worker-t474 db-t474 redis-t474"
KEY_ALLOWED="factory-t474 worker-t474 agent-runner-t474"
NEEDS_HOME="agent-runner-t474 ci-t474"  # Claude Code a act_runner si ukládají stav do HOME
failures=0

check() {  # check <popis> <podmínka jako výsledek příkazu>
    if [ "$2" = "ok" ]; then
        echo "  ✓ $1"
    else
        echo "  ✗ $1 ($2)"
        failures=$((failures + 1))
    fi
}

containers=$(docker ps --filter "label=com.docker.compose.project=$PROJECT" --format '{{.Names}}' | sort)
[ -n "$containers" ] || { echo "Továrna neběží."; exit 2; }

echo "Docker socket:"
for c in $containers; do
    mounts=$(docker inspect -f '{{range .Mounts}}{{.Source}} {{end}}' "$c")
    case "$mounts" in
        *docker.sock*) check "$c bez Docker socketu" "připojen" ;;
        *) check "$c bez Docker socketu" ok ;;
    esac
done

echo "Zpřísnění kontejnerů agentů:"
for c in $HARDENED; do
    user=$(docker exec "$c" id -u)
    ro=$(docker inspect -f '{{.HostConfig.ReadonlyRootfs}}' "$c")
    caps=$(docker inspect -f '{{.HostConfig.CapDrop}}' "$c")
    nnp=$(docker inspect -f '{{.HostConfig.SecurityOpt}}' "$c")
    mem=$(docker inspect -f '{{.HostConfig.Memory}}' "$c")
    pids=$(docker inspect -f '{{.HostConfig.PidsLimit}}' "$c")
    [ "$user" != "0" ] && r=ok || r="běží jako root"; check "$c bez root práv (uid $user)" "$r"
    [ "$ro" = "true" ] && r=ok || r="rootfs zapisovatelný"; check "$c read-only rootfs" "$r"
    case "$caps" in *ALL*) r=ok ;; *) r="CapDrop=$caps" ;; esac; check "$c bez capabilities" "$r"
    case "$nnp" in *no-new-privileges*) r=ok ;; *) r="chybí" ;; esac; check "$c no-new-privileges" "$r"
    [ "$mem" -gt 0 ] && [ "$pids" -gt 0 ] && r=ok || r="mem=$mem pids=$pids"; check "$c limity paměti a procesů" "$r"
    docker exec "$c" sh -c 'touch /usr/x 2>/dev/null' && r="zápis do /usr prošel" || r=ok
    check "$c nezapíše mimo povolené adresáře" "$r"
    case " $NEEDS_HOME " in *" $c "*) ;; *) continue ;; esac
    docker exec "$c" sh -c 'f="$HOME/.guardrails-probe"; touch "$f" && rm -f "$f"' 2>/dev/null && r=ok || r="HOME $(docker exec "$c" sh -c 'echo $HOME') není zapisovatelný"
    check "$c má zapisovatelný HOME" "$r"
done

echo "API klíč:"
for c in $containers; do
    has=$(docker exec "$c" sh -c '[ -n "${ANTHROPIC_API_KEY:-}" ] && echo yes || echo no' 2>/dev/null || echo no)
    case " $KEY_ALLOWED " in
        *" $c "*) check "$c smí mít klíč" ok ;;
        *) [ "$has" = "no" ] && r=ok || r="klíč vidí"; check "$c klíč nevidí" "$r" ;;
    esac
done

echo "Síť:"
for c in $INTERNAL_ONLY; do
    nets=$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$c")
    case "$nets" in
        *public*) check "$c jen v interní síti" "je i v public" ;;
        *backend*) check "$c jen v interní síti" ok ;;
        *) check "$c jen v interní síti" "sítě: $nets" ;;
    esac
done

echo "Porty hostitele:"
for c in $containers; do
    for ip in $(docker inspect -f '{{range $p, $b := .NetworkSettings.Ports}}{{range $b}}{{.HostIp}} {{end}}{{end}}' "$c"); do
        case "$ip" in
            127.0.0.1|::1) check "$c port jen na localhost" ok ;;
            *) check "$c port jen na localhost" "vystaven na $ip" ;;
        esac
    done
done

if [ "$failures" -eq 0 ]; then
    echo "Guardrails v pořádku."
else
    echo "Selhalo kontrol: $failures" >&2
    exit 1
fi
