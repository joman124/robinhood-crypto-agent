import { RelTime } from "@/components/Live";
import { Badge, CardHead, CoinMark } from "@/components/ui";
import { DASH, coinOf, price } from "@/lib/format";
import type { OpenOrder, Payload } from "@/lib/types";

/** "9.40% below the ask": which way, in words, so a sign is never misread. */
function gapText(o: OpenOrder): string {
  if (o.gap_pct === null) return o.limit_price && !o.quote_price ? "no saved quote" : DASH;
  const gap = Number(o.gap_pct);
  const quote = o.side === "buy" ? "ask" : "bid";
  return gap === 0 ? `at the ${quote}` : `${Math.abs(gap).toFixed(2)}% ${gap < 0 ? "below" : "above"} the ${quote}`;
}

/** Orders sent to Robinhood that have not ended, as the audit log has them. */
export function OpenOrders({ open }: { open: Payload["open_orders"] }) {
  if (!open) {
    return (
      <section className="card flush">
        <CardHead title="Open orders"><Badge>Not synced</Badge></CardHead>
        <p className="muted small pad">rhca run does not send open orders yet: its checkout needs a pull and a restart. Check the Robinhood app.</p>
      </section>
    );
  }
  const { orders, last_status_at } = open;
  return (
    <section className="card flush">
      <CardHead title="Open orders">
        <Badge tone={orders.length ? "amber" : "neutral"}>{orders.length ? `${orders.length} unfilled` : "None"}</Badge>
      </CardHead>
      {orders.length > 0 && (
        <div className="table-scroll">
          <table className="grid-table cards">
            <thead>
              <tr><th>Order</th><th className="num">Limit</th><th className="num">Latest quote</th><th className="num">Limit is</th><th className="num">Filled</th><th className="num">Last status</th></tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.proposal_id}>
                  <td className="lead">
                    <span className="asset">
                      <CoinMark symbol={o.symbol} size={28} />
                      <span>
                        <strong>{o.side.toUpperCase()} {coinOf(o.symbol)}{o.sleeve ? ` · ${o.sleeve}` : ""}</strong>
                        <small>sent <RelTime iso={o.sent_at} /> · <span className="mono">{o.proposal_id}</span></small>
                      </span>
                    </span>
                  </td>
                  <td className="num mono" data-label="Limit">{o.limit_price ? price(o.limit_price) : "market"}</td>
                  <td className="num" data-label="Latest quote"><span><span className="mono">{price(o.quote_price)}</span> {o.quoted_at && <small className="muted"><RelTime iso={o.quoted_at} /></small>}</span></td>
                  <td className="num tone-text amber" data-label="Limit is">{gapText(o)}</td>
                  <td className="num mono" data-label="Filled">{o.filled_quantity} of {o.quantity}</td>
                  <td className="num" data-label="Last status"><span>{o.state.replace(/_/g, " ")} <small className="muted"><RelTime iso={o.status_at} /></small></span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted small pad" style={{ paddingTop: 12 }}>
        From the audit log, which can lag Robinhood.{" "}
        {last_status_at ? <>Last order status logged <RelTime iso={last_status_at} />; only changes are logged.</> : "No order has been logged."}{" "}
        {orders.length > 0 && "While an order is open the desk refuses another for the same coin and sleeve. To cancel one, use the Robinhood app."}
      </p>
    </section>
  );
}
