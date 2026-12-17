# Private iPhone and iPad access

CryptoRisk AI runs on your Windows computer. The normal desktop terminal listens on loopback. The optional mobile companion runs on its own loopback port and uses Tailscale Serve for private HTTPS. The Windows computer, mobile helper and Tailscale must be running when you use Safari.

## Set up the computer and device

1. Install Tailscale from its official Windows installer and install the official Tailscale app from the iPhone or iPad App Store. Sign in on both devices. Use the tailnet that you control. Tailscale documents the availability and limits of its free personal plan. [Windows installation](https://tailscale.com/kb/1022/install-windows) · [iOS installation](https://tailscale.com/kb/1020/install-ios) · [Plan information](https://tailscale.com/pricing)
2. In the Tailscale admin console, review the connected devices. Enable device approval if available in your tailnet and approve only the devices you intend to use. Restrict access to the Windows host on TCP port 8443 to your approved operator identity or intended devices. Review any broader grants for that host and port. Confirm that tailnet MagicDNS and HTTPS certificates are enabled. [Device approval](https://tailscale.com/kb/1099/device-approval) · [Policy](https://tailscale.com/kb/1018/acls) · [HTTPS](https://tailscale.com/kb/1153/enabling-https)
3. Open `start-cryptorisk.cmd` on the Windows computer. Then open `mobile-access.cmd`, choose **Enable**, and enter the exact login shown for your operator account in Tailscale. Read the consent prompt and enter **ENABLE** to start the private Serve route. The helper displays the private address.
4. With Tailscale connected on your phone or tablet, open that HTTPS address in Safari. Use **Share → Add to Home Screen** if you want a shortcut. When Safari loses the connection, reconnect Tailscale and reload the page. [Home Screen shortcut](https://support.apple.com/guide/iphone/bookmark-a-website-iph42ab2f3a7/ios)
5. Check the access boundary before use. Your approved device should open the terminal companion. Disconnect Tailscale on that device and check that the address is unavailable. From a different tailnet login, confirm access is denied. Repeat after changing device membership or access policy.

## What is available

- Status shows whether the Windows collector is reachable.
- Alert history shows local alert and withdrawal metadata. The companion displays source-qualified Federal Reserve and BLS bulletin notices. Binance and Alternative.me financial values remain on the desktop under their existing source scopes.
- The assistant accepts questions about recent admitted Federal Reserve or BLS publications and cites original evidence. Separate eligibility is required to infer an asset effect.
- The portfolio tab calculates a hypothetical shock from the supplied position weight. It uses its own browser session and does not load desktop positions.
- You can revoke source consent from your phone. Grant new local collection scopes from the Windows terminal.

To close private access, press **Ctrl+C** in the mobile helper or run `mobile-access.cmd` and choose **Disable**. The helper only changes the matching route on TCP 8443. If it reports a conflicting route or Funnel configuration, review that configuration in Tailscale before retrying. The normal desktop launcher continues independently. [Tailscale Serve](https://tailscale.com/kb/1312/serve)

The application checks the exact configured HTTPS origin, host and single Tailscale login. The Serve layer authenticates the connection and replaces client-supplied identity headers. Keep the companion backend on loopback so that only the trusted Windows host and Serve can reach it. CORS and XSRF protection remain enabled. The product uses an in-app inbox. Safari must be connected to view it, and there is no background iOS push, offline financial cache or App Store package.

Mobile-width Chromium tests exercised the application with a local HTTPS/WebSocket proxy that simulated the Serve identity boundary. Physical iPhone and iPad testing and a real authorized tailnet are still required for device validation.
