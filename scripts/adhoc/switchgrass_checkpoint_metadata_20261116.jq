# Select exactly five missing metadata files from the verified native checkpoint plan.
# Input: full87 plan002; output: bounded transfer manifest. #1996, 2026-11-16.
# No source-body selection, copy, path discovery or network action.
# The reviewed destination is an absolute checkout on the execution host.
($ENV.COMMUNITYMECH_M5_HOST // "") as $host
| ($ENV.COMMUNITYMECH_M5_CHECKOUT // "") as $checkout
| if ($host | test("^[A-Za-z0-9][A-Za-z0-9.-]*\\z") | not)
  then error("set COMMUNITYMECH_M5_HOST to an SSH host alias") else . end
| if ($checkout | test("^(/[A-Za-z0-9_.-]+)+\\z") | not)
     or ($checkout | split("/") | any(. == "." or . == ".."))
  then error("set COMMUNITYMECH_M5_CHECKOUT to an absolute checkout") else . end
| if .remote_host != $host or .remote_checkout != $checkout
  then error("checkpoint destination differs from the initial plan") else . end
| [
  ".temp/phase2-schema-20261115/switchgrass-full-network-001.exit",
  ".temp/phase2-schema-20261115/switchgrass-full-network-001.json",
  ".temp/phase2-schema-20261115/switchgrass-full-network-001.log",
  ".temp/supplement-adoption-1996-20261115/switchgrass-canonical-coverage-local-001/receipt.json",
  ".temp/supplement-adoption-1996-20261115/switchgrass-canonical-coverage-local-001/started.json"
] as $names
| if .status != "ready" or (.reviews|length) != 1
  or .reviews[0].review_id != "20261116T011931Z-switchgrass-full-source-successor"
  then error("unexpected checkpoint plan") else . end
| [.reviews[0].files[] | select(.original_path as $p | $names | index($p))] as $selected
| if ([$selected[].original_path]|sort) != ($names|sort)
  or any($selected[]; .status != "matched" or .expected_sha256 != .actual_sha256)
  then error("missing, duplicate or changed metadata row") else . end
| {schema_version:1,
   scope:"Five existing native metadata files only; no article or figure content.",
   destination:$checkout,
   canary:".temp/phase2-schema-20261115/switchgrass-full-network-001.json",
   files:[$selected[] | {path:.original_path,sha256:.expected_sha256,bytes:.bytes}],
   total_bytes:([$selected[].bytes]|add)}
