# Management UI Preview

Run the local static server from the repository root:

```powershell
python -m http.server 5500
```

Open `http://localhost:5500/frontend/management/preview.html` and use the Owner/Admin switch in the preview badge.

The page reuses the Management Web renderer and management stylesheet. It loads only the local sample-data scripts and does not load the production API client, service adapters, Auth integration, or QR scanner loader. Network APIs are blocked in the page as a second safety layer. Sample actions are read-only; save, delete, check-in, payment, venue/account mutation, and camera controls are disabled. Details dialogs and navigation remain available for visual inspection.

Production entry points (`index.html`, `owner.html`, and `admin.html`) do not load preview scripts, data, or role-switch controls. The preview role switch is not an authentication mechanism and must not be used as evidence of authorization behavior.
