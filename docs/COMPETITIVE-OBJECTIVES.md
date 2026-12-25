# Competitive objectives

Support aims to be better for a household and its self-hosted apps. It does not claim that yet.

| What others get wrong | Answer | Test |
| --- | --- | --- |
| Replies by email open duplicate tickets in [Jira Service Management](https://community.atlassian.com/t5/Jira-Service-Management/Duplicate-tickets-in-the-Service-Desk/qaq-p/1824083), [Zoho](https://help.zoho.com/portal/en/community/topic/zoho-helpdesk-randomly-creates-duplicate-tickets-when-sender-replies-to-the-ticket) and [Oracle](https://community.oracle.com/CustomerConnect/discussion/707298/issue-with-helpdesk-creating-duplicate-tickets-using-email-communication-channel) help desks | The conversation happens in the app. Email comes last and never matches by subject | 100 replies with changed subjects create no new ticket |
| [Frappe](https://frappe.io/blog/frappe-helpdesk/frappe-helpdesk-in-2026) reports that about 3 in 4 new help desk teams never came back after the first day, with mailbox setup as the main obstacle | No mailbox is needed | From finished setup to the first received report in under 5 minutes |
| The same report found few help articles, hidden behind sign-in | Each article has its own readers, and a solved ticket becomes a draft | An article is made from a ticket in under a minute |
| Paid extras: FreeScout sells modules, and Chatwoot's community edition leaves out single sign-on and AI, according to [eesel](https://www.eesel.ai/blog/open-source-support-ticket-system), itself a vendor | Everything is included | No feature checks a license |
| Weight: a [test install of Zammad](https://geekflare.com/open-source/help-desk/) used about 2.7 GB of memory when idle | One small service and PostgreSQL | Under 256 MB when idle, database included |
| Users of Marker.io had to [ask for masking](https://feedback.marker.io/feature-request/p/hide-sensitive-information-on-screenshots), which it has since added | Blurred from the start, on the device | A picture with planted secrets never arrives unredacted |
| "Fixed" often means merged, not working for the person | Fixed for you | A ticket stays open until the fixed version is on that device |

**Watched every day:** Zammad, LibreDesk, FreeScout, Chatwoot, BugPin, Bugsink and GlitchTip. Marker.io has no release feed that was found, so it is looked at by hand.

| Document control | Value |
| --- | --- |
| Status | Planning |
| Internal document revision | rev.1 |
| External document version | 1.0.0 |
| Last edited | 2026-12-25T15:27:23+00:00 |
