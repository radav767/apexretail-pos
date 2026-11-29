# Required SMTP submission foundation, not provider acceptance

Full original scope applies. Source/contract/test hashes in manifest.json. No production configuration/mode/worker/API route was enabled. Current Settings still only permits disabled/sink business-email modes. This code alone does not deliver password reset/receipt email in the application and does not satisfy full checklist I02/M03.

Inspected test command:

```text
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/apexpos-phase11/backend /tmp/apex-phase11-release-qualified-311/bin/python -m unittest discover -s backend/tests -p 'test_phase11_smtp*.py' -v
```

17tests pass. Only synthetic credentials/addresses and new temporary EC TLS certificates. Local fixtures bind127.0.0.1/ephemeral port, generated private certificate files stay within disposable root-private test homes, cleanup closes servers and removes only owned fixture files. Tests do not inherit production settings, use a database, send real email or contact an external host. Actual TLS handshake/auth/byte capture/lost-ACK/certificate-rejection evidence is bounded to that fixture, not a vendor/real recipient witness.

Source requires explicit authorization before network, authenticated certificate/hostname-verified TLS, no downgrade; rejects unsafe mailbox/header/resource/config inputs. Stable job/time/from/to/subject/text render exact bytes and RFC Message-ID. An acknowledged submission is not inbox delivery; uncertain DATA outcomes are not retried automatically, explicit temporary/permanent rejections remain distinct and private reply/error bodies are not exposed. Durable queue/worker/current reset grant/epoch/consent/config/availability integration and provider acceptance remain required. [Contract](../../docs/PHASE11-COMMUNICATIONS-CONTRACT.md) defines next increment. Real provider/customer sends/charges/payouts remain approval-gated; Super Admin stays closed.
