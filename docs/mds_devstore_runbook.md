# Runbook: test preorder shipping on the market-driven shipping dev store

**Tracks:** kal-ops PRE-026 (#44). Background: `docs/market_driven_shipping.md`.
**Time:** about 20 minutes. **Touches:** the dev store `kal-dev-tx0rl39f` only.
Nothing here can change the live store or the preorder database.

## What this test answers

On the live store, a preorder title sits on a "Week of …" shipping profile, so
at checkout it gets its own shipping charge on top of the regular books'
charge. Once a store moves to market-driven shipping, does that still happen?
The owner's decision (PRE-023) is that it must.

## Where shipping profiles are on a market-driven shipping store

You don't need to find them. On a market-driven shipping store, the shipping
you set up yourself lives in **Settings → Markets** (each market's shipping).
The "Week of …" profiles belong to the app, not to you, so Shopify does not list
them as editable shipping profiles; at most you can switch an app's rates on or
off. The scripts below create and check them through the API and print what they
find, so the terminal output is the record.

## The three test products

| Role | Product ID | What happens to it |
|---|---|---|
| A, stands in for a preorder | 15561246277862 | Script moves it onto a "Week of Jan 17–23, 2027" profile, the way the live service does with a real preorder |
| B, stands in for a preorder | 15561246212326 | Same profile as A; used to test adding and removing |
| C, a regular in-stock book | 15561246146790 | Never touched; stays on General like any normal book |

Nothing needs a preorder tag, date or inventory setting. Which shipping profile
a product sits on is all that decides how checkout prices it.

## Part 1: terminal setup

Open Terminal in the `preorder-service` folder, then:

```bash
source .venv/bin/activate
git checkout main && git pull
export SHOPIFY_CLIENT_ID='…'        # from Railway → preorder-service → Variables
export SHOPIFY_CLIENT_SECRET='…'    # same place; never paste it anywhere else
export SHOP_URL=kal-dev-tx0rl39f.myshopify.com
unset SHIPPING_REFERENCE_PROFILE_GID SHIPPING_LOCATION_GID
```

The two `export` lines for the credentials are only needed in a new Terminal window.

## Part 2: create the dev store's carrier template

```bash
python scripts/create_carrier_template.py --from-available-carriers
```

This is a dry run. It prints the carrier services it found (USPS, UPS, DHL) for
US and "World". Then create it:

```bash
python scripts/create_carrier_template.py --from-available-carriers --apply
```

Expected last lines:

```
Created gid://shopify/DeliveryProfile/<number>  (Preorder carrier template (do not delete)) …
Next: set SHIPPING_REFERENCE_PROFILE_GID=gid://shopify/DeliveryProfile/<number>
```

Copy that `export` into Terminal:

```bash
export SHIPPING_REFERENCE_PROFILE_GID=gid://shopify/DeliveryProfile/<number>
```

If it stops with "Set SHIPPING_LOCATION_GID" or "No carrier services cover both
US and World", stop here and send the output.

## Part 3: run the check script

```bash
python scripts/mds_devstore_check.py --product-a 15561246277862 --product-b 15561246212326 --pub-date 2027-01-20
```

It prints one line per check. All should say `PASS`:

1. shop is on market-driven shipping
2. reference is the app-owned carrier template
3. week profile 'Week of Jan 17–23, 2027' exists
4. new profile is app-owned
5. assign B
6. remove B
7. re-assign B for the checkout test
8. merchant-profile write refused

Any `FAIL`: stop and send the output.

## Part 4: checkout test in the dev store's shop

1. Dev store admin → **Online Store** → **Preferences**: note the storefront
   password. Then open `https://kal-dev-tx0rl39f.myshopify.com` and enter it.
2. Run three carts. For each, go to checkout, enter any US street address
   (make one up, no real customer), continue to the **shipping method** step,
   and write down every option and price shown. You don't need to pay; empty
   the cart before the next one.

| Cart | Contents | Write down |
|---|---|---|
| 1 | A + C | every shipping option and price |
| 2 | C alone | every shipping option and price |
| 3 | A alone | every shipping option and price |

## Part 5: read the result

- **Pass:** each option in cart 1 costs about cart 2 plus cart 3, the same way
  a mixed cart is charged on the live store today.
- **Fail:** cart 1 costs the same as cart 2 (the preorder rode along for free),
  or cart 3 shows the store's own market rates as well as the carrier rates.

Either way, paste the Part 3 output and the three carts' prices into the thread
or onto PRE-026. A fail is a useful result: it tells us we need to keep preorder
titles out of the market rates before the switch.
