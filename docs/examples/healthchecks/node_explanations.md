# Healthchecks — architecture explanations

Source-backed static architecture; no live runtime was verified.

## System context

Entry interfaces are declarations or explicitly labeled candidates; I/O is scoped to the focal operation. Client API calls do not establish remote systems. Not a runtime trace.

### Healthchecks

Recognized web application interface imports (WSGI/ASGI and routing, or an application constructor). These support a web-interface candidate; invocation and live deployment are not verified.

Evidence status: framework_interface_import_candidate

- hc/accounts/urls.py:3
- hc/api/urls.py:5
- hc/api/views.py:199–262
- hc/front/urls.py:3
- hc/integrations/apprise/urls.py:3
- hc/integrations/call/urls.py:3
- hc/integrations/discord/urls.py:3
- hc/integrations/email/urls.py:3
- hc/integrations/github/urls.py:3
- hc/integrations/googlechat/urls.py:3
- hc/integrations/gotify/urls.py:3
- hc/integrations/group/urls.py:3
- hc/integrations/matrix/urls.py:3
- hc/integrations/mattermost/urls.py:3
- hc/integrations/msteamsw/urls.py:3
- hc/integrations/ntfy/urls.py:3
- hc/integrations/opsgenie/urls.py:3
- hc/integrations/pagertree/urls.py:3
- hc/integrations/pd/urls.py:3
- hc/integrations/po/urls.py:3
- hc/integrations/prometheus/urls.py:3
- hc/integrations/pushbullet/urls.py:3
- hc/integrations/rocketchat/urls.py:3
- hc/integrations/shell/urls.py:3
- hc/integrations/signal/urls.py:3
- hc/integrations/slack/urls.py:3
- hc/integrations/sms/urls.py:3
- hc/integrations/spike/urls.py:3
- hc/integrations/telegram/urls.py:3
- hc/integrations/trello/urls.py:3
- hc/integrations/victorops/urls.py:3
- hc/integrations/webhook/urls.py:3
- hc/integrations/whatsapp/urls.py:3
- hc/integrations/zulip/urls.py:3
- hc/payments/urls.py:3
- hc/urls.py:7
- hc/wsgi.py:14

### Web/API interface

Recognized web application interface imports (WSGI/ASGI and routing, or an application constructor). These support a web-interface candidate; invocation and live deployment are not verified.

Evidence status: framework_interface_import_candidate

- hc/accounts/urls.py:3
- hc/api/urls.py:5
- hc/front/urls.py:3
- hc/integrations/apprise/urls.py:3
- hc/integrations/call/urls.py:3
- hc/integrations/discord/urls.py:3
- hc/integrations/email/urls.py:3
- hc/integrations/github/urls.py:3
- hc/integrations/googlechat/urls.py:3
- hc/integrations/gotify/urls.py:3
- hc/integrations/group/urls.py:3
- hc/integrations/matrix/urls.py:3
- hc/integrations/mattermost/urls.py:3
- hc/integrations/msteamsw/urls.py:3
- hc/integrations/ntfy/urls.py:3
- hc/integrations/opsgenie/urls.py:3
- hc/integrations/pagertree/urls.py:3
- hc/integrations/pd/urls.py:3
- hc/integrations/po/urls.py:3
- hc/integrations/prometheus/urls.py:3
- hc/integrations/pushbullet/urls.py:3
- hc/integrations/rocketchat/urls.py:3
- hc/integrations/shell/urls.py:3
- hc/integrations/signal/urls.py:3
- hc/integrations/slack/urls.py:3
- hc/integrations/sms/urls.py:3
- hc/integrations/spike/urls.py:3
- hc/integrations/telegram/urls.py:3
- hc/integrations/trello/urls.py:3
- hc/integrations/victorops/urls.py:3
- hc/integrations/webhook/urls.py:3
- hc/integrations/whatsapp/urls.py:3
- hc/integrations/zulip/urls.py:3
- hc/payments/urls.py:3
- hc/urls.py:7
- hc/wsgi.py:14

### Source entry point

Declared source entry point; no running process was observed.

Evidence status: source_entry_declaration

- manage.py:7

### Returned value

Source-level output candidate for the focal operation.

Evidence status: static_io_candidate

- hc/api/views.py:210
- hc/api/views.py:213
- hc/api/views.py:253
- hc/api/views.py:262

### sqlite3.connect

Observed lexical client/API call; remote endpoint and runtime connection are not verified.

Evidence status: lexical_api_call_candidate

- hc/front/management/commands/populate_searchdb.py:17
- hc/front/views.py:517

### Relationships

- **Web/API interface → Healthchecks**: Interface candidate
  - hc/accounts/urls.py:3
  - hc/api/urls.py:5
  - hc/front/urls.py:3
  - hc/integrations/apprise/urls.py:3
  - hc/integrations/call/urls.py:3
  - hc/integrations/discord/urls.py:3
  - hc/integrations/email/urls.py:3
  - hc/integrations/github/urls.py:3
  - hc/integrations/googlechat/urls.py:3
  - hc/integrations/gotify/urls.py:3
  - hc/integrations/group/urls.py:3
  - hc/integrations/matrix/urls.py:3
  - Additional source references are retained in node_explanations.json.
- **Source entry point → Healthchecks**: Invokes
  - manage.py:7
- **Healthchecks → Returned value**: Output candidate
  - hc/api/views.py:210
  - hc/api/views.py:213
  - hc/api/views.py:253
  - hc/api/views.py:262
- **Healthchecks → sqlite3.connect**: Calls API
  - hc/front/management/commands/populate_searchdb.py:17
  - hc/front/views.py:517

## Application architecture

Functional group boundaries are logical code organization, not deployment tiers. Arrows represent static call/import candidates.

### Fetchstatus

1 indexed module(s); 0 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: urllib

- docker/fetchstatus.py

### Gunicorn

1 indexed module(s); 0 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

- docker/gunicorn.conf.py

### Accounts

69 indexed module(s); 146 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: argparse, Django, django_stubs_ext, logging, pyotp, segno, urllib

- hc/accounts/admin.py
- hc/accounts/admin.py:26–43
- hc/accounts/admin.py:46–68
- hc/accounts/admin.py:51–59
- hc/accounts/admin.py:61–68
- hc/accounts/admin.py:71–73
- hc/accounts/admin.py:77–248
- hc/accounts/admin.py:148–167
- hc/accounts/admin.py:169–173
- hc/accounts/admin.py:176–177
- hc/accounts/admin.py:180–183
- hc/accounts/admin.py:186–189
- hc/accounts/admin.py:192–195
- hc/accounts/admin.py:197–198
- hc/accounts/admin.py:200–204
- hc/accounts/admin.py:206–207
- hc/accounts/admin.py:209–212
- hc/accounts/admin.py:214–218
- hc/accounts/admin.py:220–224
- hc/accounts/admin.py:227–233
- hc/accounts/admin.py:235–238
- hc/accounts/admin.py:240–242
- hc/accounts/admin.py:244–248
- hc/accounts/admin.py:251–254
- hc/accounts/admin.py:258–291
- hc/accounts/admin.py:267–272
- hc/accounts/admin.py:274–278
- hc/accounts/admin.py:280–284
- hc/accounts/admin.py:286–287
- hc/accounts/admin.py:289–291
- hc/accounts/admin.py:294–297
- hc/accounts/admin.py:304–345
- hc/accounts/admin.py:321–325
- hc/accounts/admin.py:327–330
- hc/accounts/admin.py:332–337
- hc/accounts/admin.py:339–345
- hc/accounts/admin.py:349–356
- hc/accounts/admin.py:355–356
- hc/accounts/backends.py
- hc/accounts/backends.py:11–18
- hc/accounts/backends.py:12–18
- hc/accounts/backends.py:22–41
- hc/accounts/backends.py:23–41
- hc/accounts/backends.py:44–62
- hc/accounts/backends.py:45–62
- hc/accounts/backends.py:65–92
- hc/accounts/backends.py:72–92
- hc/accounts/decorators.py
- hc/accounts/decorators.py:16–23
- hc/accounts/decorators.py:26–57
- hc/accounts/forms.py
- hc/accounts/forms.py:19–22
- hc/accounts/forms.py:20–22
- hc/accounts/forms.py:25–64
- hc/accounts/forms.py:33–35
- hc/accounts/forms.py:37–52
- hc/accounts/forms.py:54–64
- hc/accounts/forms.py:67–93
- hc/accounts/forms.py:72–74
- hc/accounts/forms.py:76–93
- hc/accounts/forms.py:96–112
- hc/accounts/forms.py:100–112
- hc/accounts/forms.py:115–125
- hc/accounts/forms.py:119–125
- hc/accounts/forms.py:128–129
- hc/accounts/forms.py:132–142
- hc/accounts/forms.py:136–142
- hc/accounts/forms.py:145–147
- hc/accounts/forms.py:150–151
- hc/accounts/forms.py:154–155
- hc/accounts/forms.py:158–159
- hc/accounts/forms.py:162–164
- hc/accounts/forms.py:167–168
- hc/accounts/forms.py:171–188
- hc/accounts/forms.py:175–178
- hc/accounts/forms.py:180–188
- hc/accounts/forms.py:191–192
- hc/accounts/forms.py:195–196
- hc/accounts/http.py
- hc/accounts/http.py:9–11
- hc/accounts/management/commands/createsuperuser.py
- hc/accounts/management/commands/createsuperuser.py:16–91
- hc/accounts/management/commands/createsuperuser.py:19–30
- hc/accounts/management/commands/createsuperuser.py:32–37
- hc/accounts/management/commands/createsuperuser.py:39–50
- hc/accounts/management/commands/createsuperuser.py:52–91
- hc/accounts/management/commands/pruneusers.py
- hc/accounts/management/commands/pruneusers.py:14–47
- hc/accounts/management/commands/pruneusers.py:25–47
- hc/accounts/management/commands/senddeletionscheduled.py
- hc/accounts/management/commands/senddeletionscheduled.py:18–95
- hc/accounts/management/commands/senddeletionscheduled.py:21–22
- hc/accounts/management/commands/senddeletionscheduled.py:24–27
- hc/accounts/management/commands/senddeletionscheduled.py:29–67
- hc/accounts/management/commands/senddeletionscheduled.py:69–95
- hc/accounts/management/commands/sendflappingnotices.py
- hc/accounts/management/commands/sendflappingnotices.py:18–50
- hc/accounts/management/commands/sendflappingnotices.py:21–22
- hc/accounts/management/commands/sendflappingnotices.py:24–50
- hc/accounts/management/commands/sendinactivitynotices.py
- hc/accounts/management/commands/sendinactivitynotices.py:19–25
- hc/accounts/management/commands/sendinactivitynotices.py:28–90
- hc/accounts/management/commands/sendinactivitynotices.py:40–41
- hc/accounts/management/commands/sendinactivitynotices.py:43–90
- hc/accounts/middleware.py
- hc/accounts/middleware.py:15–25
- hc/accounts/middleware.py:16–17
- hc/accounts/middleware.py:19–25
- hc/accounts/middleware.py:28–82
- hc/accounts/middleware.py:38–42
- hc/accounts/middleware.py:44–82
- hc/accounts/migrations/0001_initial.py
- hc/accounts/migrations/0001_initial.py:5–34
- hc/accounts/migrations/0002_profile_ping_log_limit.py
- hc/accounts/migrations/0002_profile_ping_log_limit.py:4–13
- hc/accounts/migrations/0003_profile_token.py
- hc/accounts/migrations/0003_profile_token.py:6–15
- hc/accounts/migrations/0004_profile_api_key.py
- hc/accounts/migrations/0004_profile_api_key.py:6–15
- hc/accounts/migrations/0005_auto_20160509_0801.py
- hc/accounts/migrations/0005_auto_20160509_0801.py:8–53
- hc/accounts/migrations/0006_profile_current_team.py
- hc/accounts/migrations/0006_profile_current_team.py:7–20
- hc/accounts/migrations/0007_profile_check_limit.py
- hc/accounts/migrations/0007_profile_check_limit.py:6–15
- hc/accounts/migrations/0008_profile_bill_to.py
- hc/accounts/migrations/0008_profile_bill_to.py:6–13
- hc/accounts/migrations/0009_auto_20170714_1734.py
- hc/accounts/migrations/0009_auto_20170714_1734.py:6–21
- hc/accounts/migrations/0010_profile_team_limit.py
- hc/accounts/migrations/0010_profile_team_limit.py:6–15
- hc/accounts/migrations/0011_profile_sort.py
- hc/accounts/migrations/0011_profile_sort.py:6–15
- hc/accounts/migrations/0012_auto_20171014_1002.py
- hc/accounts/migrations/0012_auto_20171014_1002.py:8–29
- hc/accounts/migrations/0013_remove_profile_team_access_allowed.py
- hc/accounts/migrations/0013_remove_profile_team_access_allowed.py:6–11
- hc/accounts/migrations/0014_auto_20171227_1530.py
- hc/accounts/migrations/0014_auto_20171227_1530.py:8–21
- hc/accounts/migrations/0015_auto_20181029_1858.py
- hc/accounts/migrations/0015_auto_20181029_1858.py:6–20
- hc/accounts/migrations/0016_remove_profile_bill_to.py
- hc/accounts/migrations/0016_remove_profile_bill_to.py:6–9
- hc/accounts/migrations/0017_auto_20190112_1426.py
- hc/accounts/migrations/0017_auto_20190112_1426.py:10–63
- hc/accounts/migrations/0018_auto_20190112_1426.py
- hc/accounts/migrations/0018_auto_20190112_1426.py:11–31
- hc/accounts/migrations/0018_auto_20190112_1426.py:34–37
- hc/accounts/migrations/0019_project_badge_key.py
- hc/accounts/migrations/0019_project_badge_key.py:6–15
- hc/accounts/migrations/0020_auto_20190112_1950.py
- hc/accounts/migrations/0020_auto_20190112_1950.py:11–15
- hc/accounts/migrations/0020_auto_20190112_1950.py:18–21
- hc/accounts/migrations/0021_auto_20190112_2005.py
- hc/accounts/migrations/0021_auto_20190112_2005.py:6–15
- hc/accounts/migrations/0022_auto_20190114_0857.py
- hc/accounts/migrations/0022_auto_20190114_0857.py:7–18
- hc/accounts/migrations/0023_auto_20190117_1419.py
- hc/accounts/migrations/0023_auto_20190117_1419.py:6–13
- hc/accounts/migrations/0024_auto_20190119_1540.py
- hc/accounts/migrations/0024_auto_20190119_1540.py:6–12
- hc/accounts/migrations/0025_remove_member_team.py
- hc/accounts/migrations/0025_remove_member_team.py:6–9
- hc/accounts/migrations/0026_auto_20190204_2042.py
- hc/accounts/migrations/0026_auto_20190204_2042.py:8–27
- hc/accounts/migrations/0027_profile_deletion_notice_date.py
- hc/accounts/migrations/0027_profile_deletion_notice_date.py:6–15
- hc/accounts/migrations/0028_auto_20191119_1346.py
- hc/accounts/migrations/0028_auto_20191119_1346.py:6–22
- hc/accounts/migrations/0029_remove_profile_current_project.py
- hc/accounts/migrations/0029_remove_profile_current_project.py:6–16
- hc/accounts/migrations/0030_member_transfer_request_date.py
- hc/accounts/migrations/0030_member_transfer_request_date.py:6–17
- hc/accounts/migrations/0031_auto_20200803_1413.py
- hc/accounts/migrations/0031_auto_20200803_1413.py:6–27
- hc/accounts/migrations/0032_auto_20200819_0757.py
- hc/accounts/migrations/0032_auto_20200819_0757.py:6–18
- hc/accounts/migrations/0033_member_rw.py
- hc/accounts/migrations/0033_member_rw.py:6–17
- hc/accounts/migrations/0034_credential.py
- hc/accounts/migrations/0034_credential.py:10–43
- hc/accounts/migrations/0035_profile_reports.py
- hc/accounts/migrations/0035_profile_reports.py:6–21
- hc/accounts/migrations/0036_fill_profile_reports.py
- hc/accounts/migrations/0036_fill_profile_reports.py:11–14
- hc/accounts/migrations/0036_fill_profile_reports.py:17–22
- hc/accounts/migrations/0037_profile_tz.py
- hc/accounts/migrations/0037_profile_tz.py:6–17
- hc/accounts/migrations/0038_profile_theme.py
- hc/accounts/migrations/0038_profile_theme.py:6–17
- hc/accounts/migrations/0039_remove_profile_reports_allowed.py
- hc/accounts/migrations/0039_remove_profile_reports_allowed.py:6–16
- hc/accounts/migrations/0040_auto_20210722_1244.py
- hc/accounts/migrations/0040_auto_20210722_1244.py:6–24
- hc/accounts/migrations/0041_fill_role.py
- hc/accounts/migrations/0041_fill_role.py:11–14
- hc/accounts/migrations/0041_fill_role.py:17–24
- hc/accounts/migrations/0042_remove_member_rw.py
- hc/accounts/migrations/0042_remove_member_rw.py:6–16
- hc/accounts/migrations/0043_add_role_manager.py
- hc/accounts/migrations/0043_add_role_manager.py:6–19
- hc/accounts/migrations/0044_auto_20210730_0942.py
- hc/accounts/migrations/0044_auto_20210730_0942.py:6–22
- hc/accounts/migrations/0045_auto_20210908_1257.py
- hc/accounts/migrations/0045_auto_20210908_1257.py:6–22
- hc/accounts/migrations/0046_profile_deletion_scheduled_date.py
- hc/accounts/migrations/0046_profile_deletion_scheduled_date.py:6–17
- hc/accounts/migrations/0047_profile_over_limit_date.py
- hc/accounts/migrations/0047_profile_over_limit_date.py:6–17
- hc/accounts/migrations/0048_alter_profile_user.py
- hc/accounts/migrations/0048_alter_profile_user.py:8–22
- hc/accounts/migrations/0049_convert_email_lowercase.py
- hc/accounts/migrations/0049_convert_email_lowercase.py:13–36
- hc/accounts/migrations/0049_convert_email_lowercase.py:39–46
- hc/accounts/migrations/0050_fix_legacy_timezones.py
- hc/accounts/migrations/0050_fix_legacy_timezones.py:10–13
- hc/accounts/migrations/0050_fix_legacy_timezones.py:16–21
- hc/accounts/migrations/0051_alter_profile_reports.py
- hc/accounts/migrations/0051_alter_profile_reports.py:6–27
- hc/accounts/migrations/0052_remove_profile_team_limit.py
- hc/accounts/migrations/0052_remove_profile_team_limit.py:6–17
- hc/accounts/migrations/0053_alter_profile_sms_limit.py
- hc/accounts/migrations/0053_alter_profile_sms_limit.py:6–18
- hc/accounts/migrations/0054_profile_totp_last_timecode.py
- hc/accounts/migrations/0054_profile_totp_last_timecode.py:6–18
- hc/accounts/migrations/0055_profile_next_report_date_idx_and_more.py
- hc/accounts/migrations/0055_profile_next_report_date_idx_and_more.py:8–24
- hc/accounts/models.py
- hc/accounts/models.py:56–58
- hc/accounts/models.py:61–80
- hc/accounts/models.py:62–80
- hc/accounts/models.py:83–421
- hc/accounts/models.py:132–133
- hc/accounts/models.py:135–136
- hc/accounts/models.py:138–141
- hc/accounts/models.py:143–149
- hc/accounts/models.py:151–157
- hc/accounts/models.py:159–173
- hc/accounts/models.py:175–188
- hc/accounts/models.py:190–204
- hc/accounts/models.py:206–216
- hc/accounts/models.py:218–220
- hc/accounts/models.py:222–227
- hc/accounts/models.py:229–312
- hc/accounts/models.py:314–323
- hc/accounts/models.py:325–335
- hc/accounts/models.py:337–346
- hc/accounts/models.py:348–358
- hc/accounts/models.py:360–363
- hc/accounts/models.py:365–366
- hc/accounts/models.py:368–369
- hc/accounts/models.py:371–378
- hc/accounts/models.py:380–404
- hc/accounts/models.py:406–411
- hc/accounts/models.py:413–415
- hc/accounts/models.py:417–421
- hc/accounts/models.py:424–467
- hc/accounts/models.py:425–467
- hc/accounts/models.py:470–625
- hc/accounts/models.py:485–486
- hc/accounts/models.py:489–490
- hc/accounts/models.py:492–493
- hc/accounts/models.py:495–498
- hc/accounts/models.py:500–513
- hc/accounts/models.py:515–526
- hc/accounts/models.py:528–534
- hc/accounts/models.py:536–544
- hc/accounts/models.py:546–547
- hc/accounts/models.py:549–554
- hc/accounts/models.py:556–557
- hc/accounts/models.py:559–560
- hc/accounts/models.py:562–563
- hc/accounts/models.py:565–583
- hc/accounts/models.py:585–588
- hc/accounts/models.py:590–593
- hc/accounts/models.py:595–606
- hc/accounts/models.py:608–620
- hc/accounts/models.py:622–625
- hc/accounts/models.py:628–651
- hc/accounts/models.py:646–647
- hc/accounts/models.py:650–651
- hc/accounts/models.py:654–659
- hc/accounts/urls.py
- hc/accounts/views.py
- hc/accounts/views.py:59–73
- hc/accounts/views.py:76–107
- hc/accounts/views.py:110–122
- hc/accounts/views.py:125–145
- hc/accounts/views.py:148–158
- hc/accounts/views.py:162–201
- hc/accounts/views.py:205–207
- hc/accounts/views.py:210–214
- hc/accounts/views.py:218–247
- hc/accounts/views.py:250–251
- hc/accounts/views.py:254–284
- hc/accounts/views.py:288–343
- hc/accounts/views.py:348–358
- hc/accounts/views.py:362–542
- hc/accounts/views.py:546–574
- hc/accounts/views.py:580–598
- hc/accounts/views.py:603–628
- hc/accounts/views.py:631–637
- hc/accounts/views.py:641–680
- hc/accounts/views.py:685–705
- hc/accounts/views.py:710–715
- hc/accounts/views.py:720–751
- hc/accounts/views.py:756–786
- hc/accounts/views.py:791–800
- hc/accounts/views.py:805–825
- hc/accounts/views.py:828–880
- hc/accounts/views.py:883–924
- hc/accounts/views.py:928–944

### Api

141 indexed module(s); 244 function(s). Role suggested by the name 'api'; not verified.

Evidence status: logical_grouping_candidate

Observed technologies: argparse, cronsim, Django, django_stubs_ext, JSON, logging, minio, minismtpd, oncalendar, pydantic, pydantic_core, urllib

- hc/api/admin.py
- hc/api/admin.py:25–26
- hc/api/admin.py:30–82
- hc/api/admin.py:51–54
- hc/api/admin.py:56–61
- hc/api/admin.py:63–71
- hc/api/admin.py:74–82
- hc/api/admin.py:85–97
- hc/api/admin.py:89–90
- hc/api/admin.py:92–97
- hc/api/admin.py:100–111
- hc/api/admin.py:105–106
- hc/api/admin.py:108–111
- hc/api/admin.py:114–125
- hc/api/admin.py:119–120
- hc/api/admin.py:122–125
- hc/api/admin.py:128–130
- hc/api/admin.py:134–142
- hc/api/admin.py:145–163
- hc/api/admin.py:150–155
- hc/api/admin.py:157–163
- hc/api/admin.py:166–184
- hc/api/admin.py:171–175
- hc/api/admin.py:177–184
- hc/api/admin.py:187–190
- hc/api/admin.py:194–269
- hc/api/admin.py:215–216
- hc/api/admin.py:218–222
- hc/api/admin.py:224–227
- hc/api/admin.py:229–234
- hc/api/admin.py:236–238
- hc/api/admin.py:240–245
- hc/api/admin.py:248–252
- hc/api/admin.py:254–255
- hc/api/admin.py:258–265
- hc/api/admin.py:267–269
- hc/api/admin.py:272–291
- hc/api/admin.py:276–280
- hc/api/admin.py:282–291
- hc/api/admin.py:295–320
- hc/api/admin.py:314–315
- hc/api/admin.py:317–320
- hc/api/admin.py:324–326
- hc/api/apps.py
- hc/api/apps.py:13–14
- hc/api/apps.py:18–82
- hc/api/apps.py:86–128
- hc/api/decorators.py
- hc/api/decorators.py:14–18
- hc/api/decorators.py:21–22
- hc/api/decorators.py:25–30
- hc/api/decorators.py:33–68
- hc/api/decorators.py:71–93
- hc/api/decorators.py:96–120
- hc/api/forms.py
- hc/api/forms.py:9–23
- hc/api/forms.py:10–23
- hc/api/forms.py:26–29
- hc/api/management/commands/pruneobjects.py
- hc/api/management/commands/pruneobjects.py:14–44
- hc/api/management/commands/pruneobjects.py:17–44
- hc/api/management/commands/prunepingsslow.py
- hc/api/management/commands/prunepingsslow.py:14–34
- hc/api/management/commands/prunepingsslow.py:17–34
- hc/api/management/commands/prunetokenbucket.py
- hc/api/management/commands/prunetokenbucket.py:12–20
- hc/api/management/commands/prunetokenbucket.py:15–20
- hc/api/management/commands/sendalerts.py
- hc/api/management/commands/sendalerts.py:24–55
- hc/api/management/commands/sendalerts.py:58–216
- hc/api/management/commands/sendalerts.py:61–65
- hc/api/management/commands/sendalerts.py:67–79
- hc/api/management/commands/sendalerts.py:81–89
- hc/api/management/commands/sendalerts.py:91–121
- hc/api/management/commands/sendalerts.py:123–177
- hc/api/management/commands/sendalerts.py:179–182
- hc/api/management/commands/sendalerts.py:184–216
- hc/api/management/commands/sendreports.py
- hc/api/management/commands/sendreports.py:18–131
- hc/api/management/commands/sendreports.py:22–23
- hc/api/management/commands/sendreports.py:25–32
- hc/api/management/commands/sendreports.py:34–64
- hc/api/management/commands/sendreports.py:66–91
- hc/api/management/commands/sendreports.py:93–96
- hc/api/management/commands/sendreports.py:98–131
- hc/api/management/commands/smtpd.py
- hc/api/management/commands/smtpd.py:28–29
- hc/api/management/commands/smtpd.py:29
- hc/api/management/commands/smtpd.py:32–46
- hc/api/management/commands/smtpd.py:49–101
- hc/api/management/commands/smtpd.py:104–124
- hc/api/management/commands/smtpd.py:105–107
- hc/api/management/commands/smtpd.py:109–115
- hc/api/management/commands/smtpd.py:117–124
- hc/api/management/commands/smtpd.py:127–153
- hc/api/management/commands/smtpd.py:130–136
- hc/api/management/commands/smtpd.py:138–153
- hc/api/management/commands/submitchallenge.py
- hc/api/management/commands/submitchallenge.py:13–40
- hc/api/management/commands/submitchallenge.py:16–21
- hc/api/management/commands/submitchallenge.py:23–40
- hc/api/middleware.py
- hc/api/middleware.py:7–19
- hc/api/middleware.py:8–9
- hc/api/middleware.py:11–19
- hc/api/migrations/0001_initial.py
- hc/api/migrations/0001_initial.py:7–33
- hc/api/migrations/0002_auto_20150616_0732.py
- hc/api/migrations/0002_auto_20150616_0732.py:6–47
- hc/api/migrations/0003_auto_20150616_1249.py
- hc/api/migrations/0003_auto_20150616_1249.py:6–25
- hc/api/migrations/0004_auto_20150616_1319.py
- hc/api/migrations/0004_auto_20150616_1319.py:9–25
- hc/api/migrations/0005_auto_20150630_2021.py
- hc/api/migrations/0005_auto_20150630_2021.py:5–19
- hc/api/migrations/0006_check_grace.py
- hc/api/migrations/0006_check_grace.py:6–15
- hc/api/migrations/0007_ping.py
- hc/api/migrations/0007_ping.py:4–28
- hc/api/migrations/0008_auto_20150801_1213.py
- hc/api/migrations/0008_auto_20150801_1213.py:4–13
- hc/api/migrations/0009_auto_20150801_1250.py
- hc/api/migrations/0009_auto_20150801_1250.py:4–23
- hc/api/migrations/0010_channel.py
- hc/api/migrations/0010_channel.py:7–50
- hc/api/migrations/0011_notification.py
- hc/api/migrations/0011_notification.py:4–30
- hc/api/migrations/0012_auto_20150930_1922.py
- hc/api/migrations/0012_auto_20150930_1922.py:4–21
- hc/api/migrations/0013_auto_20151001_2029.py
- hc/api/migrations/0013_auto_20151001_2029.py:4–22
- hc/api/migrations/0014_auto_20151019_2039.py
- hc/api/migrations/0014_auto_20151019_2039.py:6–15
- hc/api/migrations/0015_auto_20151022_1008.py
- hc/api/migrations/0015_auto_20151022_1008.py:6–12
- hc/api/migrations/0016_auto_20151030_1107.py
- hc/api/migrations/0016_auto_20151030_1107.py:4–22
- hc/api/migrations/0017_auto_20151117_1032.py
- hc/api/migrations/0017_auto_20151117_1032.py:4–23
- hc/api/migrations/0018_remove_ping_body.py
- hc/api/migrations/0018_remove_ping_body.py:4–7
- hc/api/migrations/0019_check_tags.py
- hc/api/migrations/0019_check_tags.py:4–13
- hc/api/migrations/0020_check_n_pings.py
- hc/api/migrations/0020_check_n_pings.py:6–13
- hc/api/migrations/0021_ping_n.py
- hc/api/migrations/0021_ping_n.py:6–13
- hc/api/migrations/0022_auto_20160130_2042.py
- hc/api/migrations/0022_auto_20160130_2042.py:6–16
- hc/api/migrations/0023_auto_20160131_1919.py
- hc/api/migrations/0023_auto_20160131_1919.py:6–13
- hc/api/migrations/0024_auto_20160203_2227.py
- hc/api/migrations/0024_auto_20160203_2227.py:6–26
- hc/api/migrations/0025_auto_20160216_1214.py
- hc/api/migrations/0025_auto_20160216_1214.py:6–26
- hc/api/migrations/0026_auto_20160415_1824.py
- hc/api/migrations/0026_auto_20160415_1824.py:6–13
- hc/api/migrations/0027_auto_20161213_1059.py
- hc/api/migrations/0027_auto_20161213_1059.py:6–47
- hc/api/migrations/0028_auto_20170305_1907.py
- hc/api/migrations/0028_auto_20170305_1907.py:6–34
- hc/api/migrations/0029_auto_20170507_1251.py
- hc/api/migrations/0029_auto_20170507_1251.py:8–17
- hc/api/migrations/0030_check_last_ping_body.py
- hc/api/migrations/0030_check_last_ping_body.py:6–15
- hc/api/migrations/0031_auto_20170509_1320.py
- hc/api/migrations/0031_auto_20170509_1320.py:6–15
- hc/api/migrations/0032_auto_20170608_1158.py
- hc/api/migrations/0032_auto_20170608_1158.py:6–30
- hc/api/migrations/0033_auto_20170714_1715.py
- hc/api/migrations/0033_auto_20170714_1715.py:6–31
- hc/api/migrations/0034_auto_20171227_1530.py
- hc/api/migrations/0034_auto_20171227_1530.py:6–32
- hc/api/migrations/0035_auto_20171229_2008.py
- hc/api/migrations/0035_auto_20171229_2008.py:6–33
- hc/api/migrations/0036_auto_20180116_2243.py
- hc/api/migrations/0036_auto_20180116_2243.py:7–12
- hc/api/migrations/0037_auto_20180127_1215.py
- hc/api/migrations/0037_auto_20180127_1215.py:6–15
- hc/api/migrations/0038_auto_20180318_1306.py
- hc/api/migrations/0038_auto_20180318_1306.py:6–20
- hc/api/migrations/0039_remove_check_last_ping_body.py
- hc/api/migrations/0039_remove_check_last_ping_body.py:6–9
- hc/api/migrations/0040_auto_20180517_1336.py
- hc/api/migrations/0040_auto_20180517_1336.py:6–18
- hc/api/migrations/0041_check_desc.py
- hc/api/migrations/0041_check_desc.py:6–13
- hc/api/migrations/0042_auto_20181029_1522.py
- hc/api/migrations/0042_auto_20181029_1522.py:6–34
- hc/api/migrations/0043_channel_name.py
- hc/api/migrations/0043_channel_name.py:6–15
- hc/api/migrations/0044_auto_20181120_2004.py
- hc/api/migrations/0044_auto_20181120_2004.py:12–18
- hc/api/migrations/0044_auto_20181120_2004.py:21–24
- hc/api/migrations/0045_flip.py
- hc/api/migrations/0045_flip.py:7–60
- hc/api/migrations/0046_auto_20181218_1245.py
- hc/api/migrations/0046_auto_20181218_1245.py:6–20
- hc/api/migrations/0047_auto_20181225_2315.py
- hc/api/migrations/0047_auto_20181225_2315.py:8–17
- hc/api/migrations/0048_auto_20190102_0737.py
- hc/api/migrations/0048_auto_20190102_0737.py:11–13
- hc/api/migrations/0048_auto_20190102_0737.py:16–19
- hc/api/migrations/0049_auto_20190102_0743.py
- hc/api/migrations/0049_auto_20190102_0743.py:10–26
- hc/api/migrations/0050_ping_kind.py
- hc/api/migrations/0050_ping_kind.py:6–15
- hc/api/migrations/0051_auto_20190104_0908.py
- hc/api/migrations/0051_auto_20190104_0908.py:11–18
- hc/api/migrations/0051_auto_20190104_0908.py:21–24
- hc/api/migrations/0052_auto_20190104_1122.py
- hc/api/migrations/0052_auto_20190104_1122.py:6–12
- hc/api/migrations/0053_check_subject.py
- hc/api/migrations/0053_check_subject.py:6–15
- hc/api/migrations/0054_auto_20190112_1427.py
- hc/api/migrations/0054_auto_20190112_1427.py:7–32
- hc/api/migrations/0055_auto_20190112_1427.py
- hc/api/migrations/0055_auto_20190112_1427.py:11–17
- hc/api/migrations/0055_auto_20190112_1427.py:20–23
- hc/api/migrations/0056_auto_20190114_0857.py
- hc/api/migrations/0056_auto_20190114_0857.py:7–25
- hc/api/migrations/0057_auto_20190118_1319.py
- hc/api/migrations/0057_auto_20190118_1319.py:6–12
- hc/api/migrations/0058_auto_20190312_1716.py
- hc/api/migrations/0058_auto_20190312_1716.py:6–35
- hc/api/migrations/0059_auto_20190314_1744.py
- hc/api/migrations/0059_auto_20190314_1744.py:6–36
- hc/api/migrations/0060_tokenbucket.py
- hc/api/migrations/0060_tokenbucket.py:6–27
- hc/api/migrations/0061_webhook_values.py
- hc/api/migrations/0061_webhook_values.py:12–55
- hc/api/migrations/0061_webhook_values.py:58–63
- hc/api/migrations/0062_auto_20190720_1350.py
- hc/api/migrations/0062_auto_20190720_1350.py:7–66
- hc/api/migrations/0063_auto_20190903_0901.py
- hc/api/migrations/0063_auto_20190903_0901.py:6–46
- hc/api/migrations/0064_auto_20191119_1346.py
- hc/api/migrations/0064_auto_20191119_1346.py:6–42
- hc/api/migrations/0065_auto_20191127_1240.py
- hc/api/migrations/0065_auto_20191127_1240.py:6–48
- hc/api/migrations/0066_channel_last_error.py
- hc/api/migrations/0066_channel_last_error.py:6–17
- hc/api/migrations/0067_last_error_values.py
- hc/api/migrations/0067_last_error_values.py:11–23
- hc/api/migrations/0067_last_error_values.py:26–31
- hc/api/migrations/0068_auto_20200117_1023.py
- hc/api/migrations/0068_auto_20200117_1023.py:6–17
- hc/api/migrations/0069_auto_20200117_1227.py
- hc/api/migrations/0069_auto_20200117_1227.py:7–18
- hc/api/migrations/0070_auto_20200411_1310.py
- hc/api/migrations/0070_auto_20200411_1310.py:6–44
- hc/api/migrations/0071_check_manual_resume.py
- hc/api/migrations/0071_check_manual_resume.py:6–17
- hc/api/migrations/0072_auto_20200701_1007.py
- hc/api/migrations/0072_auto_20200701_1007.py:7–20
- hc/api/migrations/0073_auto_20200721_1000.py
- hc/api/migrations/0073_auto_20200721_1000.py:6–50
- hc/api/migrations/0074_auto_20200803_1411.py
- hc/api/migrations/0074_auto_20200803_1411.py:6–46
- hc/api/migrations/0075_auto_20200805_1004.py
- hc/api/migrations/0075_auto_20200805_1004.py:6–22
- hc/api/migrations/0076_auto_20201128_0951.py
- hc/api/migrations/0076_auto_20201128_0951.py:6–52
- hc/api/migrations/0077_auto_20210506_0755.py
- hc/api/migrations/0077_auto_20210506_0755.py:6–58
- hc/api/migrations/0078_sms_values.py
- hc/api/migrations/0078_sms_values.py:12–22
- hc/api/migrations/0078_sms_values.py:25–30
- hc/api/migrations/0079_auto_20210907_0918.py
- hc/api/migrations/0079_auto_20210907_0918.py:6–23
- hc/api/migrations/0080_fill_slug.py
- hc/api/migrations/0080_fill_slug.py:12–15
- hc/api/migrations/0080_fill_slug.py:18–23
- hc/api/migrations/0081_channel_last_notify.py
- hc/api/migrations/0081_channel_last_notify.py:6–17
- hc/api/migrations/0082_fill_last_notify.py
- hc/api/migrations/0082_fill_last_notify.py:11–20
- hc/api/migrations/0082_fill_last_notify.py:23–28
- hc/api/migrations/0083_channel_disabled.py
- hc/api/migrations/0083_channel_disabled.py:6–17
- hc/api/migrations/0084_ping_body_raw.py
- hc/api/migrations/0084_ping_body_raw.py:6–17
- hc/api/migrations/0085_ping_object_size.py
- hc/api/migrations/0085_ping_object_size.py:6–17
- hc/api/migrations/0086_remove_check_last_ping_was_fail_and_more.py
- hc/api/migrations/0086_remove_check_last_ping_was_fail_and_more.py:7–32
- hc/api/migrations/0087_check_failure_kw_check_filter_body_and_more.py
- hc/api/migrations/0087_check_failure_kw_check_filter_body_and_more.py:6–69
- hc/api/migrations/0088_fill_kw.py
- hc/api/migrations/0088_fill_kw.py:12–22
- hc/api/migrations/0088_fill_kw.py:25–30
- hc/api/migrations/0089_remove_check_subject_remove_check_subject_fail.py
- hc/api/migrations/0089_remove_check_subject_remove_check_subject_fail.py:6–20
- hc/api/migrations/0090_alter_check_filter_subject.py
- hc/api/migrations/0090_alter_check_filter_subject.py:6–17
- hc/api/migrations/0091_alter_check_filter_body.py
- hc/api/migrations/0091_alter_check_filter_body.py:6–17
- hc/api/migrations/0092_alter_check_success_kw.py
- hc/api/migrations/0092_alter_check_success_kw.py:6–18
- hc/api/migrations/0093_alter_check_failure_kw.py
- hc/api/migrations/0093_alter_check_failure_kw.py:6–18
- hc/api/migrations/0094_ping_rid_alter_channel_kind.py
- hc/api/migrations/0094_ping_rid_alter_channel_kind.py:6–54
- hc/api/migrations/0095_check_last_start_rid.py
- hc/api/migrations/0095_check_last_start_rid.py:6–17
- hc/api/migrations/0096_check_start_kw_alter_channel_kind.py
- hc/api/migrations/0096_check_start_kw_alter_channel_kind.py:6–55
- hc/api/migrations/0097_alter_channel_kind.py
- hc/api/migrations/0097_alter_channel_kind.py:6–51
- hc/api/migrations/0098_channel_last_notify_duration.py
- hc/api/migrations/0098_channel_last_notify_duration.py:6–17
- hc/api/migrations/0099_alter_channel_disabled.py
- hc/api/migrations/0099_alter_channel_disabled.py:6–17
- hc/api/migrations/0100_opsgenie_values.py
- hc/api/migrations/0100_opsgenie_values.py:12–19
- hc/api/migrations/0100_opsgenie_values.py:22–29
- hc/api/migrations/0101_alter_channel_kind.py
- hc/api/migrations/0101_alter_channel_kind.py:6–52
- hc/api/migrations/0102_alter_check_kind.py
- hc/api/migrations/0102_alter_check_kind.py:6–25
- hc/api/migrations/0103_check_badge_key.py
- hc/api/migrations/0103_check_badge_key.py:6–17
- hc/api/migrations/0104_fill_notification_code.py
- hc/api/migrations/0104_fill_notification_code.py:12–16
- hc/api/migrations/0104_fill_notification_code.py:19–24
- hc/api/migrations/0105_alter_notification_code.py
- hc/api/migrations/0105_alter_notification_code.py:8–19
- hc/api/migrations/0106_fix_tz_kiev_kyiv.py
- hc/api/migrations/0106_fix_tz_kiev_kyiv.py:11–13
- hc/api/migrations/0106_fix_tz_kiev_kyiv.py:16–21
- hc/api/migrations/0107_fix_legacy_timezones.py
- hc/api/migrations/0107_fix_legacy_timezones.py:13–16
- hc/api/migrations/0107_fix_legacy_timezones.py:19–24
- hc/api/migrations/0108_move_body_to_body_raw.py
- hc/api/migrations/0108_move_body_to_body_raw.py:11–18
- hc/api/migrations/0108_move_body_to_body_raw.py:21–28
- hc/api/migrations/0109_remove_ping_body.py
- hc/api/migrations/0109_remove_ping_body.py:6–16
- hc/api/migrations/0110_delete_hipchat_pagerteam_zendesk.py
- hc/api/migrations/0110_delete_hipchat_pagerteam_zendesk.py:11–15
- hc/api/migrations/0110_delete_hipchat_pagerteam_zendesk.py:18–23
- hc/api/migrations/0111_alter_channel_kind.py
- hc/api/migrations/0111_alter_channel_kind.py:6–50
- hc/api/migrations/0112_alter_channel_kind.py
- hc/api/migrations/0112_alter_channel_kind.py:6–50
- hc/api/migrations/0113_alter_channel_kind.py
- hc/api/migrations/0113_alter_channel_kind.py:6–50
- hc/api/migrations/0114_flip_reason.py
- hc/api/migrations/0114_flip_reason.py:6–25
- hc/api/migrations/0115_flip_api_flip_owner_created.py
- hc/api/migrations/0115_flip_api_flip_owner_created.py:6–18
- hc/api/migrations/0116_alter_check_badge_key.py
- hc/api/migrations/0116_alter_check_badge_key.py:8–19
- hc/api/migrations/0117_fill_badge_key.py
- hc/api/migrations/0117_fill_badge_key.py:10–14
- hc/api/migrations/0117_fill_badge_key.py:17–22
- hc/api/migrations/0118_alter_check_badge_key.py
- hc/api/migrations/0118_alter_check_badge_key.py:8–19
- hc/api/migrations/0119_check_filter_default_fail_check_filter_http_body_and_more.py
- hc/api/migrations/0119_check_filter_default_fail_check_filter_http_body_and_more.py:6–63
- hc/api/migrations/0120_fix_ping_kind.py
- hc/api/migrations/0120_fix_ping_kind.py:9–11
- hc/api/migrations/0120_fix_ping_kind.py:14–19
- hc/api/migrations/0121_fix_legacy_timezones_ii.py
- hc/api/migrations/0121_fix_legacy_timezones_ii.py:13–16
- hc/api/migrations/0121_fix_legacy_timezones_ii.py:19–24
- hc/api/migrations/0122_delete_msteams_linenotify.py
- hc/api/migrations/0122_delete_msteams_linenotify.py:9–12
- hc/api/migrations/0122_delete_msteams_linenotify.py:15–20
- hc/api/migrations/0123_alter_channel_kind.py
- hc/api/migrations/0123_alter_channel_kind.py:6–18
- hc/api/migrations/0124_alter_flip_id.py
- hc/api/migrations/0124_alter_flip_id.py:6–17
- hc/api/migrations/0125_alter_notification_id.py
- hc/api/migrations/0125_alter_notification_id.py:6–18
- hc/api/models.py
- hc/api/models.py:112–114
- hc/api/models.py:117–150
- hc/api/models.py:154–166
- hc/api/models.py:161–166
- hc/api/models.py:169–189
- hc/api/models.py:170–182
- hc/api/models.py:184–189
- hc/api/models.py:192–672
- hc/api/models.py:240–241
- hc/api/models.py:243–247
- hc/api/models.py:249–265
- hc/api/models.py:267–270
- hc/api/models.py:272–273
- hc/api/models.py:275–276
- hc/api/models.py:278–293
- hc/api/models.py:295–298
- hc/api/models.py:300–337
- hc/api/models.py:339–349
- hc/api/models.py:352–353
- hc/api/models.py:355–380
- hc/api/models.py:382–407
- hc/api/models.py:409–411
- hc/api/models.py:413–414
- hc/api/models.py:416–417
- hc/api/models.py:419–429
- hc/api/models.py:432–434
- hc/api/models.py:436–437
- hc/api/models.py:439–491
- hc/api/models.py:493–573
- hc/api/models.py:575–605
- hc/api/models.py:608–610
- hc/api/models.py:612–646
- hc/api/models.py:648–650
- hc/api/models.py:652–672
- hc/api/models.py:675–685
- hc/api/models.py:688–832
- hc/api/models.py:706–735
- hc/api/models.py:737–748
- hc/api/models.py:750–770
- hc/api/models.py:772–781
- hc/api/models.py:783–788
- hc/api/models.py:790–806
- hc/api/models.py:809–826
- hc/api/models.py:828–832
- hc/api/models.py:835–883
- hc/api/models.py:886–890
- hc/api/models.py:893–897
- hc/api/models.py:900–902
- hc/api/models.py:905–915
- hc/api/models.py:910–915
- hc/api/models.py:918–921
- hc/api/models.py:924–942
- hc/api/models.py:930–942
- hc/api/models.py:945–956
- hc/api/models.py:951–956
- hc/api/models.py:959–961
- hc/api/models.py:964–984
- hc/api/models.py:972–977
- hc/api/models.py:979–984
- hc/api/models.py:987–1004
- hc/api/models.py:995–1004
- hc/api/models.py:1007–1011
- hc/api/models.py:1014–1017
- hc/api/models.py:1020–1036
- hc/api/models.py:1027–1036
- hc/api/models.py:1039–1364
- hc/api/models.py:1053–1070
- hc/api/models.py:1072–1073
- hc/api/models.py:1075–1088
- hc/api/models.py:1090–1092
- hc/api/models.py:1094–1098
- hc/api/models.py:1100–1103
- hc/api/models.py:1105–1109
- hc/api/models.py:1111–1127
- hc/api/models.py:1129–1137
- hc/api/models.py:1139–1148
- hc/api/models.py:1150–1159
- hc/api/models.py:1162–1173
- hc/api/models.py:1175–1210
- hc/api/models.py:1212–1213
- hc/api/models.py:1216–1217
- hc/api/models.py:1220–1224
- hc/api/models.py:1226–1236
- hc/api/models.py:1239–1240
- hc/api/models.py:1243–1244
- hc/api/models.py:1247–1249
- hc/api/models.py:1252–1266
- hc/api/models.py:1269–1277
- hc/api/models.py:1280–1288
- hc/api/models.py:1291–1300
- hc/api/models.py:1303–1305
- hc/api/models.py:1307–1311
- hc/api/models.py:1314–1316
- hc/api/models.py:1319–1321
- hc/api/models.py:1324–1326
- hc/api/models.py:1329–1331
- hc/api/models.py:1334–1335
- hc/api/models.py:1338–1339
- hc/api/models.py:1342–1343
- hc/api/models.py:1346–1347
- hc/api/models.py:1350–1352
- hc/api/models.py:1355–1359
- hc/api/models.py:1362–1364
- hc/api/models.py:1367–1382
- hc/api/models.py:1381–1382
- hc/api/models.py:1385–1387
- hc/api/models.py:1390–1464
- hc/api/models.py:1415–1419
- hc/api/models.py:1421–1439
- hc/api/models.py:1441–1446
- hc/api/models.py:1449–1464
- hc/api/models.py:1467–1608
- hc/api/models.py:1473–1495
- hc/api/models.py:1498–1509
- hc/api/models.py:1512–1523
- hc/api/models.py:1526–1530
- hc/api/models.py:1533–1538
- hc/api/models.py:1541–1543
- hc/api/models.py:1546–1551
- hc/api/models.py:1554–1558
- hc/api/models.py:1561–1566
- hc/api/models.py:1569–1574
- hc/api/models.py:1577–1581
- hc/api/models.py:1584–1589
- hc/api/models.py:1592–1602
- hc/api/models.py:1605–1608
- hc/api/transports.py
- hc/api/transports.py:19–42
- hc/api/transports.py:45–53
- hc/api/transports.py:56–59
- hc/api/transports.py:57–59
- hc/api/transports.py:62–122
- hc/api/transports.py:63–64
- hc/api/transports.py:66–74
- hc/api/transports.py:76–85
- hc/api/transports.py:87–103
- hc/api/transports.py:105–117
- hc/api/transports.py:119–122
- hc/api/transports.py:125–129
- hc/api/transports.py:128–129
- hc/api/transports.py:132–244
- hc/api/transports.py:134–136
- hc/api/transports.py:139–164
- hc/api/transports.py:167–196
- hc/api/transports.py:200–220
- hc/api/transports.py:224–244
- hc/api/urls.py
- hc/api/urls.py:10–17
- hc/api/urls.py:13–14
- hc/api/urls.py:16–17
- hc/api/urls.py:20–27
- hc/api/urls.py:23–24
- hc/api/urls.py:26–27
- hc/api/views.py
- hc/api/views.py:48–50
- hc/api/views.py:49–50
- hc/api/views.py:53–58
- hc/api/views.py:61–157
- hc/api/views.py:86–93
- hc/api/views.py:97–100
- hc/api/views.py:104–112
- hc/api/views.py:116–132
- hc/api/views.py:134–141
- hc/api/views.py:154–157
- hc/api/views.py:179–186
- hc/api/views.py:189–194
- hc/api/views.py:199–262
- hc/api/views.py:266–305
- hc/api/views.py:308–330
- hc/api/views.py:333–429
- hc/api/views.py:433–458
- hc/api/views.py:462–482
- hc/api/views.py:487–491
- hc/api/views.py:497–500
- hc/api/views.py:504–509
- hc/api/views.py:515–519
- hc/api/views.py:523–540
- hc/api/views.py:544–552
- hc/api/views.py:557–564
- hc/api/views.py:570–591
- hc/api/views.py:597–613
- hc/api/views.py:619–643
- hc/api/views.py:649–669
- hc/api/views.py:672–692
- hc/api/views.py:698–700
- hc/api/views.py:706–710
- hc/api/views.py:716–733
- hc/api/views.py:739–747
- hc/api/views.py:752–801
- hc/api/views.py:806–834
- hc/api/views.py:839–875
- hc/api/views.py:878–893
- hc/api/views.py:896–901
- hc/api/views.py:905–979

### Front

14 indexed module(s); 130 function(s). Role suggested by the name 'front'; not verified.

Evidence status: logical_grouping_candidate

Observed technologies: cronsim, Django, django_stubs_ext, JSON, logging, oncalendar, SQLite, urllib

- hc/front/admin.py
- hc/front/context_processors.py
- hc/front/context_processors.py:7–11
- hc/front/decorators.py
- hc/front/decorators.py:13–24
- hc/front/forms.py
- hc/front/forms.py:18–19
- hc/front/forms.py:22–29
- hc/front/forms.py:32–46
- hc/front/forms.py:38–46
- hc/front/forms.py:49–76
- hc/front/forms.py:56–57
- hc/front/forms.py:59–60
- hc/front/forms.py:62–76
- hc/front/forms.py:79–88
- hc/front/forms.py:91–99
- hc/front/forms.py:95–96
- hc/front/forms.py:98–99
- hc/front/forms.py:102–104
- hc/front/forms.py:107–113
- hc/front/forms.py:112–113
- hc/front/forms.py:116–118
- hc/front/forms.py:121–127
- hc/front/forms.py:126–127
- hc/front/forms.py:130–132
- hc/front/forms.py:135–152
- hc/front/forms.py:140–149
- hc/front/forms.py:151–152
- hc/front/forms.py:155–175
- hc/front/forms.py:159–166
- hc/front/forms.py:168–175
- hc/front/forms.py:178–179
- hc/front/forms.py:182–183
- hc/front/forms.py:186–210
- hc/front/forms.py:198–201
- hc/front/forms.py:203–206
- hc/front/forms.py:208–210
- hc/front/forms.py:213–214
- hc/front/forms.py:217–222
- hc/front/management/commands/populate_searchdb.py
- hc/front/management/commands/populate_searchdb.py:13–42
- hc/front/management/commands/populate_searchdb.py:16–42
- hc/front/management/commands/pygmentize.py
- hc/front/management/commands/pygmentize.py:17–25
- hc/front/management/commands/pygmentize.py:28–53
- hc/front/management/commands/pygmentize.py:31–53
- hc/front/management/commands/render_docs.py
- hc/front/management/commands/render_docs.py:11–48
- hc/front/management/commands/render_docs.py:14–48
- hc/front/models.py
- hc/front/templatetags/asciitable.py
- hc/front/templatetags/asciitable.py:10–40
- hc/front/templatetags/asciitable.py:11–13
- hc/front/templatetags/asciitable.py:15–16
- hc/front/templatetags/asciitable.py:18–20
- hc/front/templatetags/asciitable.py:22–40
- hc/front/templatetags/asciitable.py:43–56
- hc/front/templatetags/asciitable.py:44–45
- hc/front/templatetags/asciitable.py:47–56
- hc/front/templatetags/asciitable.py:60–87
- hc/front/templatetags/asciitable.py:91–96
- hc/front/templatetags/asciitable.py:100–105
- hc/front/templatetags/hc_extras.py
- hc/front/templatetags/hc_extras.py:33–34
- hc/front/templatetags/hc_extras.py:38–39
- hc/front/templatetags/hc_extras.py:43–44
- hc/front/templatetags/hc_extras.py:48–52
- hc/front/templatetags/hc_extras.py:56–57
- hc/front/templatetags/hc_extras.py:61–65
- hc/front/templatetags/hc_extras.py:69–79
- hc/front/templatetags/hc_extras.py:83–91
- hc/front/templatetags/hc_extras.py:95–96
- hc/front/templatetags/hc_extras.py:100–101
- hc/front/templatetags/hc_extras.py:105–106
- hc/front/templatetags/hc_extras.py:110–129
- hc/front/templatetags/hc_extras.py:132–134
- hc/front/templatetags/hc_extras.py:137–139
- hc/front/templatetags/hc_extras.py:142–143
- hc/front/templatetags/hc_extras.py:146–147
- hc/front/templatetags/hc_extras.py:151–165
- hc/front/templatetags/hc_extras.py:168–170
- hc/front/templatetags/hc_extras.py:174–179
- hc/front/templatetags/hc_extras.py:183–187
- hc/front/templatetags/hc_extras.py:191–203
- hc/front/templatetags/hc_extras.py:207–213
- hc/front/templatetags/hc_extras.py:217–218
- hc/front/templatetags/hc_extras.py:222–223
- hc/front/templatetags/hc_extras.py:227–228
- hc/front/templatetags/hc_extras.py:232–260
- hc/front/templatetags/hc_extras.py:269–274
- hc/front/templatetags/hc_extras.py:278–279
- hc/front/templatetags/hc_extras.py:283–284
- hc/front/templatetags/hc_extras.py:288–289
- hc/front/templatetags/hc_extras.py:293–294
- hc/front/templatetags/hc_extras.py:298–299
- hc/front/templatetags/hc_extras.py:303–304
- hc/front/templatetags/hc_extras.py:308–312
- hc/front/templatetags/hc_extras.py:316–322
- hc/front/templatetags/hc_extras.py:326–327
- hc/front/templatetags/hc_extras.py:331–332
- hc/front/templatetags/hc_extras.py:336–337
- hc/front/templatetags/linemode.py
- hc/front/templatetags/linemode.py:10–17
- hc/front/templatetags/linemode.py:11–12
- hc/front/templatetags/linemode.py:14–17
- hc/front/templatetags/linemode.py:21–44
- hc/front/templatetags/linemode.py:48–53
- hc/front/urls.py
- hc/front/validators.py
- hc/front/validators.py:14–34
- hc/front/validators.py:17–31
- hc/front/validators.py:33–34
- hc/front/validators.py:37–51
- hc/front/validators.py:40–51
- hc/front/validators.py:54–69
- hc/front/validators.py:57–69
- hc/front/validators.py:72–77
- hc/front/validators.py:75–77
- hc/front/views.py
- hc/front/views.py:77–101
- hc/front/views.py:104–109
- hc/front/views.py:112–137
- hc/front/views.py:140–145
- hc/front/views.py:148–161
- hc/front/views.py:164–169
- hc/front/views.py:172–184
- hc/front/views.py:187–194
- hc/front/views.py:197–207
- hc/front/views.py:210–214
- hc/front/views.py:217–220
- hc/front/views.py:224–314
- hc/front/views.py:317–340
- hc/front/views.py:345–359
- hc/front/views.py:362–364
- hc/front/views.py:367–383
- hc/front/views.py:386–420
- hc/front/views.py:424–438
- hc/front/views.py:441–442
- hc/front/views.py:445–473
- hc/front/views.py:476–497
- hc/front/views.py:501–522
- hc/front/views.py:525–526
- hc/front/views.py:531–555
- hc/front/views.py:560–578
- hc/front/views.py:583–603
- hc/front/views.py:608–672
- hc/front/views.py:676–689
- hc/front/views.py:694–719
- hc/front/views.py:722–741
- hc/front/views.py:745–808
- hc/front/views.py:812–827
- hc/front/views.py:832–855
- hc/front/views.py:860–873
- hc/front/views.py:878–883
- hc/front/views.py:888–912
- hc/front/views.py:915–916
- hc/front/views.py:919–965
- hc/front/views.py:969–996
- hc/front/views.py:999–1005
- hc/front/views.py:1009–1047
- hc/front/views.py:1051–1056
- hc/front/views.py:1060–1081
- hc/front/views.py:1086–1125
- hc/front/views.py:1128–1157
- hc/front/views.py:1161–1207
- hc/front/views.py:1211–1283
- hc/front/views.py:1287–1294
- hc/front/views.py:1299–1307
- hc/front/views.py:1312–1344
- hc/front/views.py:1349–1354
- hc/front/views.py:1358–1405
- hc/front/views.py:1408–1439
- hc/front/views.py:1442–1449

### Integrations

110 indexed module(s); 165 function(s). Role suggested by the name 'integrations'; not verified.

Evidence status: logical_grouping_candidate

Observed technologies: Django, JSON, jwt, logging, pydantic, urllib

- hc/integrations/apprise/apps.py
- hc/integrations/apprise/apps.py:11–12
- hc/integrations/apprise/apps.py:16–36
- hc/integrations/apprise/forms.py
- hc/integrations/apprise/forms.py:6–8
- hc/integrations/apprise/transport.py
- hc/integrations/apprise/transport.py:16–35
- hc/integrations/apprise/transport.py:17–35
- hc/integrations/apprise/urls.py
- hc/integrations/apprise/views.py
- hc/integrations/apprise/views.py:18–34
- hc/integrations/apprise/views.py:39–42
- hc/integrations/call/transport.py
- hc/integrations/call/transport.py:17–65
- hc/integrations/call/transport.py:24–34
- hc/integrations/call/transport.py:36–37
- hc/integrations/call/transport.py:39–65
- hc/integrations/call/urls.py
- hc/integrations/call/views.py
- hc/integrations/call/views.py:19–41
- hc/integrations/discord/transport.py
- hc/integrations/discord/transport.py:11–27
- hc/integrations/discord/transport.py:13–17
- hc/integrations/discord/transport.py:19–23
- hc/integrations/discord/transport.py:25–27
- hc/integrations/discord/urls.py
- hc/integrations/discord/views.py
- hc/integrations/discord/views.py:26–42
- hc/integrations/discord/views.py:47–90
- hc/integrations/email/forms.py
- hc/integrations/email/forms.py:8–24
- hc/integrations/email/forms.py:14–21
- hc/integrations/email/forms.py:23–24
- hc/integrations/email/transport.py
- hc/integrations/email/transport.py:18–58
- hc/integrations/email/transport.py:61–64
- hc/integrations/email/transport.py:67–123
- hc/integrations/email/transport.py:68–117
- hc/integrations/email/transport.py:119–123
- hc/integrations/email/urls.py
- hc/integrations/email/views.py
- hc/integrations/email/views.py:18–65
- hc/integrations/email/views.py:69–72
- hc/integrations/email/views.py:75–82
- hc/integrations/email/views.py:86–115
- hc/integrations/github/client.py
- hc/integrations/github/client.py:13–14
- hc/integrations/github/client.py:17–18
- hc/integrations/github/client.py:21–36
- hc/integrations/github/client.py:39–40
- hc/integrations/github/client.py:43–46
- hc/integrations/github/client.py:49–72
- hc/integrations/github/client.py:75–76
- hc/integrations/github/client.py:79–80
- hc/integrations/github/client.py:83–105
- hc/integrations/github/client.py:108–109
- hc/integrations/github/client.py:112–134
- hc/integrations/github/forms.py
- hc/integrations/github/forms.py:6–18
- hc/integrations/github/forms.py:10–18
- hc/integrations/github/transport.py
- hc/integrations/github/transport.py:13–56
- hc/integrations/github/transport.py:14–15
- hc/integrations/github/transport.py:18–25
- hc/integrations/github/transport.py:27–56
- hc/integrations/github/urls.py
- hc/integrations/github/views.py
- hc/integrations/github/views.py:28–41
- hc/integrations/github/views.py:46–89
- hc/integrations/github/views.py:95–132
- hc/integrations/googlechat/transport.py
- hc/integrations/googlechat/transport.py:11–15
- hc/integrations/googlechat/transport.py:14–15
- hc/integrations/googlechat/transport.py:18–77
- hc/integrations/googlechat/transport.py:19–77
- hc/integrations/googlechat/urls.py
- hc/integrations/googlechat/views.py
- hc/integrations/googlechat/views.py:16–17
- hc/integrations/googlechat/views.py:21–38
- hc/integrations/gotify/forms.py
- hc/integrations/gotify/forms.py:10–27
- hc/integrations/gotify/forms.py:26–27
- hc/integrations/gotify/transport.py
- hc/integrations/gotify/transport.py:10–44
- hc/integrations/gotify/transport.py:11–13
- hc/integrations/gotify/transport.py:15–16
- hc/integrations/gotify/transport.py:18–44
- hc/integrations/gotify/urls.py
- hc/integrations/gotify/views.py
- hc/integrations/gotify/views.py:16–47
- hc/integrations/gotify/views.py:51–54
- hc/integrations/group/forms.py
- hc/integrations/group/forms.py:8–23
- hc/integrations/group/forms.py:9–16
- hc/integrations/group/forms.py:22–23
- hc/integrations/group/transport.py
- hc/integrations/group/transport.py:7–21
- hc/integrations/group/transport.py:8–21
- hc/integrations/group/urls.py
- hc/integrations/group/views.py
- hc/integrations/group/views.py:15–37
- hc/integrations/group/views.py:41–44
- hc/integrations/matrix/client.py
- hc/integrations/matrix/client.py:17–19
- hc/integrations/matrix/client.py:18–19
- hc/integrations/matrix/client.py:22–23
- hc/integrations/matrix/client.py:26–42
- hc/integrations/matrix/forms.py
- hc/integrations/matrix/forms.py:8–22
- hc/integrations/matrix/forms.py:12–22
- hc/integrations/matrix/transport.py
- hc/integrations/matrix/transport.py:12–40
- hc/integrations/matrix/transport.py:13–19
- hc/integrations/matrix/transport.py:21–40
- hc/integrations/matrix/urls.py
- hc/integrations/matrix/views.py
- hc/integrations/matrix/views.py:20–47
- hc/integrations/mattermost/transport.py
- hc/integrations/mattermost/transport.py:10–16
- hc/integrations/mattermost/transport.py:11–16
- hc/integrations/mattermost/urls.py
- hc/integrations/mattermost/views.py
- hc/integrations/mattermost/views.py:17–18
- hc/integrations/mattermost/views.py:23–39
- hc/integrations/msteamsw/transport.py
- hc/integrations/msteamsw/transport.py:13–114
- hc/integrations/msteamsw/transport.py:14–16
- hc/integrations/msteamsw/transport.py:18–108
- hc/integrations/msteamsw/transport.py:110–114
- hc/integrations/msteamsw/urls.py
- hc/integrations/msteamsw/views.py
- hc/integrations/msteamsw/views.py:18–34
- hc/integrations/ntfy/forms.py
- hc/integrations/ntfy/forms.py:10–46
- hc/integrations/ntfy/forms.py:45–46
- hc/integrations/ntfy/transport.py
- hc/integrations/ntfy/transport.py:9–55
- hc/integrations/ntfy/transport.py:10–13
- hc/integrations/ntfy/transport.py:15–16
- hc/integrations/ntfy/transport.py:18–55
- hc/integrations/ntfy/urls.py
- hc/integrations/ntfy/views.py
- hc/integrations/ntfy/views.py:15–40
- hc/integrations/ntfy/views.py:44–47
- hc/integrations/opsgenie/forms.py
- hc/integrations/opsgenie/forms.py:6–9
- hc/integrations/opsgenie/transport.py
- hc/integrations/opsgenie/transport.py:15–75
- hc/integrations/opsgenie/transport.py:20–28
- hc/integrations/opsgenie/transport.py:30–75
- hc/integrations/opsgenie/urls.py
- hc/integrations/opsgenie/views.py
- hc/integrations/opsgenie/views.py:19–36
- hc/integrations/pagertree/transport.py
- hc/integrations/pagertree/transport.py:9–32
- hc/integrations/pagertree/transport.py:10–32
- hc/integrations/pagertree/urls.py
- hc/integrations/pagertree/views.py
- hc/integrations/pagertree/views.py:21–37
- hc/integrations/pd/forms.py
- hc/integrations/pd/forms.py:6–8
- hc/integrations/pd/transport.py
- hc/integrations/pd/transport.py:11–51
- hc/integrations/pd/transport.py:14–51
- hc/integrations/pd/urls.py
- hc/integrations/pd/views.py
- hc/integrations/pd/views.py:29–57
- hc/integrations/pd/views.py:63–85
- hc/integrations/pd/views.py:90–92
- hc/integrations/po/forms.py
- hc/integrations/po/forms.py:6–14
- hc/integrations/po/forms.py:11–14
- hc/integrations/po/transport.py
- hc/integrations/po/transport.py:16–89
- hc/integrations/po/transport.py:24–36
- hc/integrations/po/transport.py:38–40
- hc/integrations/po/transport.py:42–89
- hc/integrations/po/urls.py
- hc/integrations/po/views.py
- hc/integrations/po/views.py:28–30
- hc/integrations/po/views.py:35–52
- hc/integrations/po/views.py:57–122
- hc/integrations/prometheus/urls.py
- hc/integrations/prometheus/views.py
- hc/integrations/prometheus/views.py:27–34
- hc/integrations/prometheus/views.py:38–133
- hc/integrations/pushbullet/transport.py
- hc/integrations/pushbullet/transport.py:9–23
- hc/integrations/pushbullet/transport.py:10–23
- hc/integrations/pushbullet/urls.py
- hc/integrations/pushbullet/views.py
- hc/integrations/pushbullet/views.py:27–47
- hc/integrations/pushbullet/views.py:50–51
- hc/integrations/pushbullet/views.py:56–93
- hc/integrations/rocketchat/transport.py
- hc/integrations/rocketchat/transport.py:13–65
- hc/integrations/rocketchat/transport.py:14–16
- hc/integrations/rocketchat/transport.py:18–58
- hc/integrations/rocketchat/transport.py:60–65
- hc/integrations/rocketchat/urls.py
- hc/integrations/rocketchat/views.py
- hc/integrations/rocketchat/views.py:17–18
- hc/integrations/rocketchat/views.py:23–39
- hc/integrations/shell/forms.py
- hc/integrations/shell/forms.py:8–15
- hc/integrations/shell/forms.py:14–15
- hc/integrations/shell/transport.py
- hc/integrations/shell/transport.py:13–46
- hc/integrations/shell/transport.py:14–21
- hc/integrations/shell/transport.py:23–46
- hc/integrations/shell/urls.py
- hc/integrations/shell/views.py
- hc/integrations/shell/views.py:18–42
- hc/integrations/shell/views.py:47–50
- hc/integrations/signal/forms.py
- hc/integrations/signal/forms.py:9–29
- hc/integrations/signal/forms.py:14–29
- hc/integrations/signal/forms.py:32–52
- hc/integrations/signal/forms.py:36–43
- hc/integrations/signal/forms.py:45–52
- hc/integrations/signal/transport.py
- hc/integrations/signal/transport.py:20–24
- hc/integrations/signal/transport.py:21–24
- hc/integrations/signal/transport.py:27–189
- hc/integrations/signal/transport.py:54–58
- hc/integrations/signal/transport.py:61–103
- hc/integrations/signal/transport.py:106–157
- hc/integrations/signal/transport.py:159–189
- hc/integrations/signal/urls.py
- hc/integrations/signal/views.py
- hc/integrations/signal/views.py:23–53
- hc/integrations/signal/views.py:58–61
- hc/integrations/signal/views.py:66–95
- hc/integrations/signal/views.py:101–127
- hc/integrations/slack/transport.py
- hc/integrations/slack/transport.py:18–25
- hc/integrations/slack/transport.py:21–25
- hc/integrations/slack/transport.py:28–97
- hc/integrations/slack/transport.py:31–86
- hc/integrations/slack/transport.py:88–94
- hc/integrations/slack/transport.py:96–97
- hc/integrations/slack/transport.py:100–126
- hc/integrations/slack/transport.py:102–120
- hc/integrations/slack/transport.py:122–126
- hc/integrations/slack/urls.py
- hc/integrations/slack/views.py
- hc/integrations/slack/views.py:26–46
- hc/integrations/slack/views.py:51–53
- hc/integrations/slack/views.py:59–78
- hc/integrations/slack/views.py:84–122
- hc/integrations/sms/transport.py
- hc/integrations/sms/transport.py:16–75
- hc/integrations/sms/transport.py:23–34
- hc/integrations/sms/transport.py:36–40
- hc/integrations/sms/transport.py:42–75
- hc/integrations/sms/urls.py
- hc/integrations/sms/views.py
- hc/integrations/sms/views.py:18–50
- hc/integrations/sms/views.py:55–58
- hc/integrations/spike/transport.py
- hc/integrations/spike/transport.py:9–29
- hc/integrations/spike/transport.py:10–29
- hc/integrations/spike/urls.py
- hc/integrations/spike/views.py
- hc/integrations/spike/views.py:18–34
- hc/integrations/telegram/forms.py
- hc/integrations/telegram/forms.py:6–7
- hc/integrations/telegram/management/commands/settelegramwebhook.py
- hc/integrations/telegram/management/commands/settelegramwebhook.py:14–35
- hc/integrations/telegram/management/commands/settelegramwebhook.py:17–35
- hc/integrations/telegram/transport.py
- hc/integrations/telegram/transport.py:13–16
- hc/integrations/telegram/transport.py:14–16
- hc/integrations/telegram/transport.py:19–91
- hc/integrations/telegram/transport.py:38–53
- hc/integrations/telegram/transport.py:56–65
- hc/integrations/telegram/transport.py:67–91
- hc/integrations/telegram/urls.py
- hc/integrations/telegram/views.py
- hc/integrations/telegram/views.py:31–35
- hc/integrations/telegram/views.py:38–41
- hc/integrations/telegram/views.py:44–55
- hc/integrations/telegram/views.py:48–55
- hc/integrations/telegram/views.py:60–98
- hc/integrations/telegram/views.py:102–108
- hc/integrations/telegram/views.py:113–146
- hc/integrations/trello/forms.py
- hc/integrations/trello/forms.py:8–15
- hc/integrations/trello/forms.py:14–15
- hc/integrations/trello/transport.py
- hc/integrations/trello/transport.py:9–32
- hc/integrations/trello/transport.py:12–13
- hc/integrations/trello/transport.py:15–32
- hc/integrations/trello/urls.py
- hc/integrations/trello/views.py
- hc/integrations/trello/views.py:27–59
- hc/integrations/trello/views.py:62–64
- hc/integrations/trello/views.py:67–70
- hc/integrations/trello/views.py:79–102
- hc/integrations/victorops/transport.py
- hc/integrations/victorops/transport.py:12–38
- hc/integrations/victorops/transport.py:14–18
- hc/integrations/victorops/transport.py:20–38
- hc/integrations/victorops/urls.py
- hc/integrations/victorops/views.py
- hc/integrations/victorops/views.py:18–34
- hc/integrations/webhook/forms.py
- hc/integrations/webhook/forms.py:11–16
- hc/integrations/webhook/forms.py:19–52
- hc/integrations/webhook/forms.py:22–46
- hc/integrations/webhook/forms.py:48–52
- hc/integrations/webhook/forms.py:55–80
- hc/integrations/webhook/forms.py:69–77
- hc/integrations/webhook/forms.py:79–80
- hc/integrations/webhook/transport.py
- hc/integrations/webhook/transport.py:13–96
- hc/integrations/webhook/transport.py:14–61
- hc/integrations/webhook/transport.py:63–67
- hc/integrations/webhook/transport.py:69–96
- hc/integrations/webhook/urls.py
- hc/integrations/webhook/views.py
- hc/integrations/webhook/views.py:18–50
- hc/integrations/webhook/views.py:55–58
- hc/integrations/whatsapp/apps.py
- hc/integrations/whatsapp/apps.py:11–12
- hc/integrations/whatsapp/apps.py:16–42
- hc/integrations/whatsapp/transport.py
- hc/integrations/whatsapp/transport.py:17–91
- hc/integrations/whatsapp/transport.py:24–37
- hc/integrations/whatsapp/transport.py:39–43
- hc/integrations/whatsapp/transport.py:45–91
- hc/integrations/whatsapp/urls.py
- hc/integrations/whatsapp/views.py
- hc/integrations/whatsapp/views.py:17–48
- hc/integrations/whatsapp/views.py:53–56
- hc/integrations/zulip/forms.py
- hc/integrations/zulip/forms.py:12–22
- hc/integrations/zulip/forms.py:21–22
- hc/integrations/zulip/transport.py
- hc/integrations/zulip/transport.py:13–53
- hc/integrations/zulip/transport.py:18–26
- hc/integrations/zulip/transport.py:28–53
- hc/integrations/zulip/urls.py
- hc/integrations/zulip/views.py
- hc/integrations/zulip/views.py:18–34

### Lib

13 indexed module(s); 73 function(s). Role suggested by the name 'lib'; not verified.

Evidence status: logical_grouping_candidate

Observed technologies: Django, fido2, JSON, logging, pycurl, statsd, urllib

- hc/lib/badges.py
- hc/lib/badges.py:79–83
- hc/lib/badges.py:86–100
- hc/lib/badges.py:103–105
- hc/lib/badges.py:108–118
- hc/lib/curl.py
- hc/lib/curl.py:27–29
- hc/lib/curl.py:28–29
- hc/lib/curl.py:32–42
- hc/lib/curl.py:33–35
- hc/lib/curl.py:37–38
- hc/lib/curl.py:41–42
- hc/lib/curl.py:45–48
- hc/lib/curl.py:51–52
- hc/lib/curl.py:55–210
- hc/lib/curl.py:214–224
- hc/lib/curl.py:228–247
- hc/lib/date.py
- hc/lib/date.py:10–14
- hc/lib/date.py:11–14
- hc/lib/date.py:24–40
- hc/lib/date.py:43–62
- hc/lib/date.py:65–81
- hc/lib/date.py:84–100
- hc/lib/date.py:103–118
- hc/lib/date.py:121–132
- hc/lib/date.py:135–145
- hc/lib/date.py:148–161
- hc/lib/emails.py
- hc/lib/emails.py:15–35
- hc/lib/emails.py:18–20
- hc/lib/emails.py:22–35
- hc/lib/emails.py:38–71
- hc/lib/emails.py:74–88
- hc/lib/emails.py:91–92
- hc/lib/emails.py:95–96
- hc/lib/emails.py:99–108
- hc/lib/emails.py:111–112
- hc/lib/emails.py:115–117
- hc/lib/emails.py:120–122
- hc/lib/emails.py:125–127
- hc/lib/emails.py:130–132
- hc/lib/emails.py:135–137
- hc/lib/emails.py:140–141
- hc/lib/emails.py:144–145
- hc/lib/emails.py:148–149
- hc/lib/emails.py:152–153
- hc/lib/html.py
- hc/lib/html.py:9–30
- hc/lib/html.py:10–14
- hc/lib/html.py:16–18
- hc/lib/html.py:20–22
- hc/lib/html.py:24–26
- hc/lib/html.py:28–30
- hc/lib/html.py:33–39
- hc/lib/html.py:42–78
- hc/lib/s3.py
- hc/lib/s3.py:26–27
- hc/lib/s3.py:30–47
- hc/lib/s3.py:54–75
- hc/lib/s3.py:78–100
- hc/lib/s3.py:103–117
- hc/lib/s3.py:120–146
- hc/lib/s3.py:149–158
- hc/lib/signing.py
- hc/lib/signing.py:9–10
- hc/lib/signing.py:13–39
- hc/lib/signing.py:16–24
- hc/lib/signing.py:26–29
- hc/lib/signing.py:31–39
- hc/lib/signing.py:42–43
- hc/lib/signing.py:46–48
- hc/lib/statsd.py
- hc/lib/statsd.py:8–20
- hc/lib/statsd.py:13–14
- hc/lib/statsd.py:16–17
- hc/lib/statsd.py:19–20
- hc/lib/statsd.py:23–41
- hc/lib/string.py
- hc/lib/string.py:10–47
- hc/lib/string.py:50–51
- hc/lib/string.py:54–60
- hc/lib/typealias.py
- hc/lib/tz.py
- hc/lib/urls.py
- hc/lib/urls.py:10–12
- hc/lib/urls.py:15–21
- hc/lib/webauthn.py
- hc/lib/webauthn.py:17–50
- hc/lib/webauthn.py:18–21
- hc/lib/webauthn.py:23–44
- hc/lib/webauthn.py:46–50
- hc/lib/webauthn.py:53–69
- hc/lib/webauthn.py:54–57
- hc/lib/webauthn.py:59–61
- hc/lib/webauthn.py:63–69

### Logs

6 indexed module(s); 8 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: Django, logging

- hc/logs/__init__.py
- hc/logs/__init__.py:11–29
- hc/logs/__init__.py:12–29
- hc/logs/admin.py
- hc/logs/admin.py:14–60
- hc/logs/admin.py:27–28
- hc/logs/admin.py:30–38
- hc/logs/admin.py:41–52
- hc/logs/admin.py:54–55
- hc/logs/admin.py:57–60
- hc/logs/management/commands/sendlogs.py
- hc/logs/management/commands/sendlogs.py:14–31
- hc/logs/management/commands/sendlogs.py:17–31
- hc/logs/migrations/0001_initial.py
- hc/logs/migrations/0001_initial.py:7–44
- hc/logs/migrations/0002_record_host.py
- hc/logs/migrations/0002_record_host.py:6–17
- hc/logs/models.py
- hc/logs/models.py:18–29
- hc/logs/models.py:26–29

### Payments

13 indexed module(s); 4 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: Django

- hc/payments/context_processors.py
- hc/payments/context_processors.py:7–8
- hc/payments/migrations/0001_initial.py
- hc/payments/migrations/0001_initial.py:5–35
- hc/payments/migrations/0002_subscription_plan_id.py
- hc/payments/migrations/0002_subscription_plan_id.py:4–13
- hc/payments/migrations/0003_subscription_address_id.py
- hc/payments/migrations/0003_subscription_address_id.py:6–15
- hc/payments/migrations/0004_subscription_send_invoices.py
- hc/payments/migrations/0004_subscription_send_invoices.py:6–15
- hc/payments/migrations/0005_subscription_plan_name.py
- hc/payments/migrations/0005_subscription_plan_name.py:6–15
- hc/payments/migrations/0006_subscription_invoice_email.py
- hc/payments/migrations/0006_subscription_invoice_email.py:6–15
- hc/payments/migrations/0007_auto_20200727_1430.py
- hc/payments/migrations/0007_auto_20200727_1430.py:6–22
- hc/payments/migrations/0008_subscription_setup_date.py
- hc/payments/migrations/0008_subscription_setup_date.py:6–17
- hc/payments/migrations/0009_alter_subscription_user.py
- hc/payments/migrations/0009_alter_subscription_user.py:8–22
- hc/payments/models.py
- hc/payments/models.py:7–23
- hc/payments/models.py:21–23
- hc/payments/urls.py
- hc/payments/views.py
- hc/payments/views.py:9–11
- hc/payments/views.py:15–17

### Settings

1 indexed module(s); 6 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: Django, django_stubs_ext, urllib

- hc/settings.py
- hc/settings.py:25–30
- hc/settings.py:33–38
- hc/settings.py:42
- hc/settings.py:46
- hc/settings.py:49–66
- hc/settings.py:310–311

### Test

1 indexed module(s); 6 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: Django

- hc/test.py
- hc/test.py:24–108
- hc/test.py:25–72
- hc/test.py:74–77
- hc/test.py:79–82
- hc/test.py:84–91
- hc/test.py:93–97
- hc/test.py:99–108

### Urls

1 indexed module(s); 0 function(s). Role suggested by the name 'urls'; not verified.

Evidence status: logical_grouping_candidate

Observed technologies: Django, urllib

- hc/urls.py

### Wsgi

1 indexed module(s); 0 function(s). Role suggested by the name 'wsgi'; not verified.

Evidence status: logical_grouping_candidate

Observed technologies: Django

- hc/wsgi.py

### Manage

1 indexed module(s); 0 function(s). Responsibility not established.

Evidence status: logical_grouping_candidate

Observed technologies: logging

- manage.py

### Relationships

- **Test → Accounts**: Imports
  - hc/test.py:11
- **Integrations → Lib**: absolute_reverse, alert + more
  - hc/integrations/call/transport.py:12
  - hc/integrations/discord/transport.py:8
  - hc/integrations/discord/views.py:18
  - hc/integrations/discord/views.py:19
  - hc/integrations/discord/views.py:33
  - hc/integrations/discord/views.py:67
  - hc/integrations/discord/views.py:69
  - hc/integrations/email/transport.py:12
  - hc/integrations/email/transport.py:13
  - hc/integrations/email/transport.py:77
  - hc/integrations/email/transport.py:114
  - hc/integrations/github/client.py:8
  - Additional source references are retained in node_explanations.json.
- **Integrations → Accounts**: Imports
  - hc/integrations/apprise/views.py:10
  - hc/integrations/call/views.py:10
  - hc/integrations/discord/views.py:14
  - hc/integrations/email/transport.py:9
  - hc/integrations/email/views.py:12
  - hc/integrations/googlechat/views.py:10
  - hc/integrations/gotify/views.py:9
  - hc/integrations/group/views.py:9
  - hc/integrations/matrix/views.py:11
  - hc/integrations/mattermost/views.py:9
  - hc/integrations/msteamsw/views.py:9
  - hc/integrations/ntfy/views.py:9
  - Additional source references are retained in node_explanations.json.
- **Integrations → Api**: TokenBucket.authorize_signal, TokenBucket.au…
  - hc/integrations/apprise/transport.py:5
  - hc/integrations/apprise/transport.py:6
  - hc/integrations/apprise/views.py:11
  - hc/integrations/call/transport.py:10
  - hc/integrations/call/transport.py:11
  - hc/integrations/call/views.py:11
  - hc/integrations/discord/transport.py:5
  - hc/integrations/discord/transport.py:6
  - hc/integrations/discord/views.py:15
  - hc/integrations/email/transport.py:10
  - hc/integrations/email/transport.py:11
  - hc/integrations/email/transport.py:92
  - Additional source references are retained in node_explanations.json.
- **Integrations → Front**: _get_project_for_user, _get_rw_project_for_u…
  - hc/integrations/apprise/views.py:12
  - hc/integrations/apprise/views.py:13
  - hc/integrations/apprise/views.py:40
  - hc/integrations/call/views.py:12
  - hc/integrations/call/views.py:13
  - hc/integrations/call/views.py:14
  - hc/integrations/call/views.py:20
  - hc/integrations/discord/views.py:16
  - hc/integrations/discord/views.py:17
  - hc/integrations/discord/views.py:27
  - hc/integrations/discord/views.py:53
  - hc/integrations/email/views.py:14
  - Additional source references are retained in node_explanations.json.
- **Logs → Lib**: absolute_reverse
  - hc/logs/management/commands/sendlogs.py:10
  - hc/logs/management/commands/sendlogs.py:21
- **Accounts → Payments**: Imports
  - hc/accounts/views.py:42
- **Accounts → Lib**: absolute_reverse, day_boundaries + more
  - hc/accounts/decorators.py:12
  - hc/accounts/decorators.py:13
  - hc/accounts/forms.py:16
  - hc/accounts/management/commands/senddeletionscheduled.py:15
  - hc/accounts/management/commands/senddeletionscheduled.py:88
  - hc/accounts/management/commands/sendflappingnotices.py:13
  - hc/accounts/management/commands/sendflappingnotices.py:44
  - hc/accounts/management/commands/sendinactivitynotices.py:14
  - hc/accounts/management/commands/sendinactivitynotices.py:79
  - hc/accounts/middleware.py:12
  - hc/accounts/migrations/0050_fix_legacy_timezones.py:7
  - hc/accounts/models.py:24
  - Additional source references are retained in node_explanations.json.
- **Accounts → Api**: TokenBucket.authorize_auth_ip, TokenBucket.a…
  - hc/accounts/admin.py:21
  - hc/accounts/decorators.py:11
  - hc/accounts/forms.py:14
  - hc/accounts/forms.py:38
  - hc/accounts/forms.py:49
  - hc/accounts/forms.py:80
  - hc/accounts/forms.py:84
  - hc/accounts/forms.py:105
  - hc/accounts/management/commands/senddeletionscheduled.py:14
  - hc/accounts/management/commands/sendflappingnotices.py:12
  - hc/accounts/management/commands/sendinactivitynotices.py:13
  - hc/accounts/views.py:39
  - Additional source references are retained in node_explanations.json.
- **Accounts → Front**: Imports
  - hc/accounts/forms.py:15
- **Api → Integrations**: Signal._read_replies
  - hc/api/management/commands/submitchallenge.py:10
  - hc/api/management/commands/submitchallenge.py:32
- **Api → Lib**: absolute_reverse, call_limit + more
  - hc/api/admin.py:20
  - hc/api/admin.py:76
  - hc/api/decorators.py:11
  - hc/api/management/commands/pruneobjects.py:11
  - hc/api/management/commands/pruneobjects.py:23
  - hc/api/management/commands/sendalerts.py:19
  - hc/api/management/commands/smtpd.py:18
  - hc/api/management/commands/smtpd.py:19
  - hc/api/management/commands/smtpd.py:44
  - hc/api/management/commands/smtpd.py:80
  - hc/api/management/commands/smtpd.py:82
  - hc/api/management/commands/smtpd.py:84
  - Additional source references are retained in node_explanations.json.
- **Api → Accounts**: Imports
  - hc/api/decorators.py:10
  - hc/api/management/commands/sendreports.py:15
  - hc/api/models.py:31
  - hc/api/views.py:38
- **Api → Front**: sortchecks
  - hc/api/transports.py:9
  - hc/api/transports.py:101
- **Urls → Accounts**: Imports
  - hc/urls.py:9
- **Front → Lib**: absolute_reverse, absolute_url + more
  - hc/front/decorators.py:10
  - hc/front/management/commands/populate_searchdb.py:10
  - hc/front/management/commands/populate_searchdb.py:37
  - hc/front/management/commands/populate_searchdb.py:38
  - hc/front/templatetags/hc_extras.py:17
  - hc/front/templatetags/hc_extras.py:23
  - hc/front/templatetags/hc_extras.py:34
  - hc/front/templatetags/hc_extras.py:39
  - hc/front/templatetags/hc_extras.py:44
  - hc/front/templatetags/hc_extras.py:50
  - hc/front/templatetags/hc_extras.py:52
  - hc/front/templatetags/hc_extras.py:77
  - Additional source references are retained in node_explanations.json.
- **Front → Accounts**: Imports
  - hc/front/views.py:42
  - hc/front/views.py:43
- **Front → Api**: prepare_durations
  - hc/front/views.py:44
  - hc/front/views.py:946

## Data flow

Grouped static, flow-insensitive data lineage. Edges are dependencies, not chronological execution. Variable membership and API evidence remain available for drill-down.

### Input parameters

Function parameters referenced by the lineage graph. Variables: check, code, request

Evidence status: deterministic_grouping

Data items: check, code, request

- hc/api/views.py:199
- hc/api/views.py:208

### Related data: headers, remote_addr

Statically grouped source variables: headers, remote_addr, parts, scheme, method, ua. Observed operations: Attribute, headers.get, Subscript, remote_addr.split Variables: headers, remote_addr, parts, scheme, method, ua

Evidence status: deterministic_grouping

Data items: headers, remote_addr, parts, scheme, method, ua

- hc/api/views.py:215
- hc/api/views.py:216
- hc/api/views.py:217
- hc/api/views.py:222
- hc/api/views.py:224
- hc/api/views.py:226
- hc/api/views.py:227
- hc/api/views.py:228

### Related data: body, body_text

Statically grouped source variables: body, body_text. Observed operations: Subscript, body.decode Variables: body, body_text

Evidence status: deterministic_grouping

Data items: body, body_text

- hc/api/views.py:229
- hc/api/views.py:238

### Related data: rid, rid_str

Statically grouped source variables: rid, rid_str. Observed operations: Tuple, uuid.UUID Variables: rid, rid_str

Evidence status: deterministic_grouping

Data items: rid, rid_str

- hc/api/views.py:250
- hc/api/views.py:254

### Returned value preparation

Statically grouped source variables: response. Observed operations: django.http.HttpResponse, str, Constant Variables: response

Evidence status: deterministic_grouping

Data items: response

- hc/api/views.py:258
- hc/api/views.py:260
- hc/api/views.py:261

### Returned value

Observed API call candidate. 

Evidence status: static_io_candidate

Data items: Returned value

- hc/api/views.py:210

### Returned value

Observed API call candidate. 

Evidence status: static_io_candidate

Data items: Returned value

- hc/api/views.py:213

### Returned value

Observed API call candidate. 

Evidence status: static_io_candidate

Data items: Returned value

- hc/api/views.py:253

### Returned value

Observed API call candidate. 

Evidence status: static_io_candidate

Data items: Returned value

- hc/api/views.py:262

### Relationships

- **Input parameters → Related data: headers, remote_addr**: request
  - hc/api/views.py:215
- **Input parameters → Related data: body, body_text**: request
  - hc/api/views.py:229
- **Input parameters → Related data: rid, rid_str**: request
  - hc/api/views.py:250
- **Returned value preparation → Returned value**: response
  - hc/api/views.py:262

## Detailed operation workflow

AST control-flow overview, not a runtime trace. Some complex nested regions are unexpanded. Natural-language labels can be model interpretations; exact source anchors are retained.

### Invoke ping

Entry into the focal function.

Evidence status: ast_source

- hc/api/views.py:199

### Test condition

Evaluate Python condition: check is None.

Evidence status: ast_source

- hc/api/views.py:206

### Exception-handling region

Nested control structure grouped into one source region; its detailed control transfers are not represented.

Evidence status: ast_source

- hc/api/views.py:207–210

### Test condition

Evaluate Python condition: exitstatus is not None and exitstatus > 255.

Evidence status: ast_source

- hc/api/views.py:212

### Unexpanded control path

Control transfer within this region is not expanded; boundary marker, not an actual function exit.

Evidence status: ast_source

- hc/api/views.py:207–210

### Return from function

Explicit return statement: HttpResponseBadRequest('invalid url format')

Evidence status: ast_source

- hc/api/views.py:213

### Call get, split

Source lines 215–217. Assignments/updates: headers, remote_addr, remote_addr. Lexical calls: headers.get, remote_addr.split.

Evidence status: ast_source

- hc/api/views.py:215–217

### Test condition

Evaluate Python condition: not valid_ip(remote_addr).

Evidence status: ast_source

- hc/api/views.py:221

### Call split

Source lines 222–222. Assignments/updates: parts. Lexical calls: remote_addr.split.

Evidence status: ast_source

- hc/api/views.py:222

### Call get

Source lines 226–229. Assignments/updates: scheme, method, ua, body. Lexical calls: headers.get.

Evidence status: ast_source

- hc/api/views.py:226–229

### Test condition

Evaluate Python condition: len(parts) == 4 and ':' in parts[-1].

Evidence status: ast_source

- hc/api/views.py:223

### Test condition

Evaluate Python condition: exitstatus is not None and exitstatus > 0.

Evidence status: ast_source

- hc/api/views.py:231

### Call split

Source lines 224–224. Assignments/updates: remote_addr. Lexical calls: remote_addr.split.

Evidence status: ast_source

- hc/api/views.py:224

### Set action

Source lines 232–232. Assignments/updates: action. No direct named calls indexed in this block.

Evidence status: ast_source

- hc/api/views.py:232

### Test condition

Evaluate Python condition: check.methods == 'POST' and method != 'POST'.

Evidence status: ast_source

- hc/api/views.py:234

### Set action

Source lines 235–235. Assignments/updates: action. No direct named calls indexed in this block.

Evidence status: ast_source

- hc/api/views.py:235

### Test condition

Evaluate Python condition: action != 'ign' and check.filter_http_body.

Evidence status: ast_source

- hc/api/views.py:237

### Call decode

Source lines 238–238. Assignments/updates: body_text. Lexical calls: body.decode.

Evidence status: ast_source

- hc/api/views.py:238

### Call get

Source lines 250–250. Assignments/updates: (rid, rid_str). Lexical calls: request.GET.get.

Evidence status: ast_source

- hc/api/views.py:250

### Test condition

Evaluate Python condition: check.failure_kw and match_keywords(body_text, check.failure_kw).

Evidence status: ast_source

- hc/api/views.py:239

### Test condition

Evaluate Python condition: rid_str is not None.

Evidence status: ast_source

- hc/api/views.py:251

### Set action

Source lines 240–240. Assignments/updates: action. No direct named calls indexed in this block.

Evidence status: ast_source

- hc/api/views.py:240

### Test condition

Evaluate Python condition: check.success_kw and match_keywords(body_text, check.success_kw).

Evidence status: ast_source

- hc/api/views.py:241

### Test condition

Evaluate Python condition: not is_valid_uuid_string(rid_str).

Evidence status: ast_source

- hc/api/views.py:252

### Call ping, HttpResponse

Source lines 256–258. Assignments/updates: response. Lexical calls: check.ping, HttpResponse.

Evidence status: ast_source

- hc/api/views.py:256–258

### Set action

Source lines 242–242. Assignments/updates: action. No direct named calls indexed in this block.

Evidence status: ast_source

- hc/api/views.py:242

### Test condition

Evaluate Python condition: check.start_kw and match_keywords(body_text, check.start_kw).

Evidence status: ast_source

- hc/api/views.py:243

### Return from function

Explicit return statement: HttpResponseBadRequest('invalid uuid format')

Evidence status: ast_source

- hc/api/views.py:253

### Call UUID

Source lines 254–254. Assignments/updates: rid. Lexical calls: UUID.

Evidence status: ast_source

- hc/api/views.py:254

### Test condition

Evaluate Python condition: settings.PING_BODY_LIMIT is not None.

Evidence status: ast_source

- hc/api/views.py:259

### Set action

Source lines 244–244. Assignments/updates: action. No direct named calls indexed in this block.

Evidence status: ast_source

- hc/api/views.py:244

### Test condition

Evaluate Python condition: check.filter_default_fail.

Evidence status: ast_source

- hc/api/views.py:245

### Call str

Source lines 260–260. Assignments/updates: response['Ping-Body-Limit']. Lexical calls: str.

Evidence status: ast_source

- hc/api/views.py:260

### Set response['Access-Control-Allow-Origin']

Source lines 261–261. Assignments/updates: response['Access-Control-Allow-Origin']. No direct named calls indexed in this block.

Evidence status: ast_source

- hc/api/views.py:261

### Set action

Source lines 246–246. Assignments/updates: action. No direct named calls indexed in this block.

Evidence status: ast_source

- hc/api/views.py:246

### Set action

Source lines 248–248. Assignments/updates: action. No direct named calls indexed in this block.

Evidence status: ast_source

- hc/api/views.py:248

### Return from function

Explicit return statement: response

Evidence status: ast_source

- hc/api/views.py:262

### Relationships

- **Set response['Access-Control-Allow-Origin'] → Return from function**: static_control_transfer
  - hc/api/views.py:261
- **Call str → Set response['Access-Control-Allow-Origin']**: static_control_transfer
  - hc/api/views.py:260
- **Test condition → Call str**: condition true
  - hc/api/views.py:259
- **Test condition → Set response['Access-Control-Allow-Origin']**: condition false
  - hc/api/views.py:259
- **Call ping, HttpResponse → Test condition**: static_control_transfer
  - hc/api/views.py:256–258
- **Call UUID → Call ping, HttpResponse**: static_control_transfer
  - hc/api/views.py:254
- **Test condition → Return from function**: condition true
  - hc/api/views.py:252
- **Test condition → Call UUID**: condition false
  - hc/api/views.py:252
- **Test condition → Test condition**: condition true
  - hc/api/views.py:251
- **Test condition → Call ping, HttpResponse**: condition false
  - hc/api/views.py:251
- **Call get → Test condition**: static_control_transfer
  - hc/api/views.py:250
- **Set action → Call get**: static_control_transfer
  - hc/api/views.py:240
- **Set action → Call get**: static_control_transfer
  - hc/api/views.py:242
- **Set action → Call get**: static_control_transfer
  - hc/api/views.py:244
- **Set action → Call get**: static_control_transfer
  - hc/api/views.py:246
- **Set action → Call get**: static_control_transfer
  - hc/api/views.py:248
- **Test condition → Set action**: condition true
  - hc/api/views.py:245
- **Test condition → Set action**: condition false
  - hc/api/views.py:245
- **Test condition → Set action**: condition true
  - hc/api/views.py:243
- **Test condition → Test condition**: condition false
  - hc/api/views.py:243
- **Test condition → Set action**: condition true
  - hc/api/views.py:241
- **Test condition → Test condition**: condition false
  - hc/api/views.py:241
- **Test condition → Set action**: condition true
  - hc/api/views.py:239
- **Test condition → Test condition**: condition false
  - hc/api/views.py:239
- **Call decode → Test condition**: static_control_transfer
  - hc/api/views.py:238
- **Test condition → Call decode**: condition true
  - hc/api/views.py:237
- **Test condition → Call get**: condition false
  - hc/api/views.py:237
- **Set action → Test condition**: static_control_transfer
  - hc/api/views.py:235
- **Test condition → Set action**: condition true
  - hc/api/views.py:234
- **Test condition → Test condition**: condition false
  - hc/api/views.py:234
- **Set action → Test condition**: static_control_transfer
  - hc/api/views.py:232
- **Test condition → Set action**: condition true
  - hc/api/views.py:231
- **Test condition → Test condition**: condition false
  - hc/api/views.py:231
- **Call get → Test condition**: static_control_transfer
  - hc/api/views.py:226–229
- **Call split → Call get**: static_control_transfer
  - hc/api/views.py:224
- **Test condition → Call split**: condition true
  - hc/api/views.py:223
- **Test condition → Call get**: condition false
  - hc/api/views.py:223
- **Call split → Test condition**: static_control_transfer
  - hc/api/views.py:222
- **Test condition → Call split**: condition true
  - hc/api/views.py:221
- **Test condition → Call get**: condition false
  - hc/api/views.py:221
- **Call get, split → Test condition**: static_control_transfer
  - hc/api/views.py:215–217
- **Test condition → Return from function**: condition true
  - hc/api/views.py:212
- **Test condition → Call get, split**: condition false
  - hc/api/views.py:212
- **Exception-handling region → Test condition**: normal completion
  - hc/api/views.py:207–210
- **Exception-handling region → Unexpanded control path**: other possible path
  - hc/api/views.py:207–210
- **Test condition → Exception-handling region**: condition true
  - hc/api/views.py:206
- **Test condition → Test condition**: condition false
  - hc/api/views.py:206
- **Invoke ping → Test condition**: static_control_transfer
  - hc/api/views.py:199

## Declared deployment architecture

Static configuration only. No live deployment, network exposure, or logical-component-to-container mapping is asserted.

### db

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

Observed technologies: PostgreSQL

- docker/docker-compose.yml:5

### web

Configuration resource declaration, not observed live infrastructure.

Evidence status: configuration_declaration

- docker/docker-compose.yml:12

### docker/Dockerfile

Build configuration

Evidence status: configuration_declaration

- docker/Dockerfile:1

### Relationships

- **web → docker/Dockerfile**: Builds using
  - docker/docker-compose.yml:13
- **web → db**: Startup dependency
  - docker/docker-compose.yml:27

## Technology stack

The stack is import-derived, not a verified installed dependency list.

### argparse

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/accounts/management/commands/createsuperuser.py:4
- hc/api/management/commands/sendalerts.py:6
- hc/api/management/commands/sendreports.py:5
- hc/api/management/commands/smtpd.py:7
- hc/api/management/commands/submitchallenge.py:5

### SQLite

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/front/management/commands/populate_searchdb.py:3
- hc/front/views.py:7

### urllib

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- docker/fetchstatus.py:14
- hc/accounts/models.py:10
- hc/accounts/views.py:6
- hc/api/apps.py:5
- hc/api/urls.py:3
- hc/front/templatetags/hc_extras.py:6
- hc/front/validators.py:4
- hc/front/views.py:14
- hc/integrations/discord/views.py:5
- hc/integrations/github/views.py:5
- hc/integrations/gotify/transport.py:3
- hc/integrations/matrix/client.py:3
- hc/integrations/matrix/transport.py:3
- hc/integrations/pd/views.py:5
- hc/integrations/po/views.py:5
- hc/integrations/prometheus/views.py:4
- hc/integrations/pushbullet/views.py:5
- hc/integrations/slack/views.py:5
- hc/integrations/trello/views.py:4
- hc/integrations/webhook/transport.py:4
- hc/lib/curl.py:10
- hc/lib/urls.py:3
- hc/settings.py:15
- hc/urls.py:3

### logging

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/accounts/views.py:3
- hc/api/management/commands/prunepingsslow.py:3
- hc/api/management/commands/sendalerts.py:3
- hc/api/transports.py:3
- hc/front/views.py:4
- hc/integrations/call/transport.py:3
- hc/integrations/discord/views.py:3
- hc/integrations/email/transport.py:5
- hc/integrations/github/client.py:1
- hc/integrations/pagertree/views.py:3
- hc/integrations/po/transport.py:3
- hc/integrations/pushbullet/views.py:3
- hc/integrations/signal/transport.py:4
- hc/integrations/slack/transport.py:3
- hc/integrations/slack/views.py:3
- hc/integrations/sms/transport.py:3
- hc/integrations/trello/views.py:3
- hc/integrations/whatsapp/transport.py:4
- hc/lib/s3.py:3
- hc/logs/__init__.py:3
- hc/logs/models.py:3
- manage.py:2

### JSON

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/api/decorators.py:3
- hc/api/management/commands/submitchallenge.py:3
- hc/api/migrations/0044_auto_20181120_2004.py:5
- hc/api/migrations/0061_webhook_values.py:5
- hc/api/migrations/0078_sms_values.py:5
- hc/api/migrations/0100_opsgenie_values.py:5
- hc/api/models.py:5
- hc/front/forms.py:3
- hc/integrations/email/forms.py:3
- hc/integrations/github/views.py:3
- hc/integrations/gotify/forms.py:3
- hc/integrations/ntfy/forms.py:3
- hc/integrations/opsgenie/views.py:3
- hc/integrations/pd/views.py:3
- hc/integrations/shell/forms.py:3
- hc/integrations/signal/forms.py:3
- hc/integrations/signal/transport.py:3
- hc/integrations/signal/views.py:3
- hc/integrations/telegram/views.py:3
- hc/integrations/trello/forms.py:3
- hc/integrations/webhook/forms.py:3
- hc/integrations/webhook/transport.py:3
- hc/integrations/webhook/views.py:3
- hc/integrations/whatsapp/transport.py:3
- hc/integrations/zulip/forms.py:3
- hc/lib/curl.py:8
- hc/lib/webauthn.py:3

### cronsim

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/api/models.py:16
- hc/api/views.py:13
- hc/front/validators.py:6
- hc/front/views.py:18

### django_stubs_ext

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/accounts/admin.py:18
- hc/api/admin.py:17
- hc/front/views.py:39
- hc/settings.py:17

### fido2

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/lib/webauthn.py:8
- hc/lib/webauthn.py:9

### jwt

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/integrations/github/client.py:4

### minio

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/api/management/commands/pruneobjects.py:8

### minismtpd

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/api/management/commands/smtpd.py:15

### oncalendar

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/api/models.py:28
- hc/api/views.py:34
- hc/front/validators.py:9
- hc/front/views.py:40

### pycurl

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/lib/curl.py:12

### pydantic

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/api/models.py:29
- hc/api/views.py:35
- hc/integrations/call/transport.py:8
- hc/integrations/github/client.py:6
- hc/integrations/matrix/client.py:6
- hc/integrations/opsgenie/transport.py:6
- hc/integrations/po/transport.py:7
- hc/integrations/pushbullet/views.py:13
- hc/integrations/signal/transport.py:11
- hc/integrations/sms/transport.py:7
- hc/integrations/telegram/transport.py:6
- hc/integrations/telegram/views.py:20
- hc/integrations/trello/views.py:12
- hc/integrations/whatsapp/transport.py:8
- hc/integrations/zulip/transport.py:6

### pydantic_core

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/api/views.py:36

### pyotp

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/accounts/forms.py:10
- hc/accounts/forms.py:11
- hc/accounts/views.py:9

### segno

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/accounts/views.py:10

### statsd

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/lib/statsd.py:4
- hc/lib/statsd.py:5

### Django

Imported technology or library candidate; installed version and execution are not verified.

Evidence status: observed_import

- hc/accounts/admin.py:7
- hc/accounts/admin.py:8
- hc/accounts/admin.py:9
- hc/accounts/admin.py:10
- hc/accounts/admin.py:11
- hc/accounts/admin.py:12
- hc/accounts/admin.py:13
- hc/accounts/admin.py:14
- hc/accounts/admin.py:15
- hc/accounts/admin.py:16
- hc/accounts/admin.py:17
- hc/accounts/backends.py:3
- hc/accounts/backends.py:4
- hc/accounts/backends.py:5
- hc/accounts/decorators.py:7
- hc/accounts/decorators.py:8
- hc/accounts/decorators.py:9
- hc/accounts/forms.py:6
- hc/accounts/forms.py:7
- hc/accounts/forms.py:8
- hc/accounts/forms.py:9
- hc/accounts/http.py:3
- hc/accounts/http.py:4
- hc/accounts/management/commands/createsuperuser.py:8
- hc/accounts/management/commands/createsuperuser.py:9
- hc/accounts/management/commands/createsuperuser.py:10
- hc/accounts/management/commands/pruneusers.py:6
- hc/accounts/management/commands/pruneusers.py:7
- hc/accounts/management/commands/pruneusers.py:8
- hc/accounts/management/commands/pruneusers.py:9
- hc/accounts/management/commands/senddeletionscheduled.py:7
- hc/accounts/management/commands/senddeletionscheduled.py:8
- hc/accounts/management/commands/senddeletionscheduled.py:9
- hc/accounts/management/commands/senddeletionscheduled.py:10
- hc/accounts/management/commands/senddeletionscheduled.py:11
- hc/accounts/management/commands/sendflappingnotices.py:7
- hc/accounts/management/commands/sendflappingnotices.py:8
- hc/accounts/management/commands/sendflappingnotices.py:9
- hc/accounts/management/commands/sendflappingnotices.py:10
- hc/accounts/management/commands/sendinactivitynotices.py:7
- hc/accounts/management/commands/sendinactivitynotices.py:8
- hc/accounts/management/commands/sendinactivitynotices.py:9
- hc/accounts/management/commands/sendinactivitynotices.py:10
- hc/accounts/middleware.py:5
- hc/accounts/middleware.py:6
- hc/accounts/middleware.py:7
- hc/accounts/middleware.py:8
- hc/accounts/migrations/0001_initial.py:1
- hc/accounts/migrations/0001_initial.py:2
- hc/accounts/migrations/0002_profile_ping_log_limit.py:1
- hc/accounts/migrations/0003_profile_token.py:3
- hc/accounts/migrations/0004_profile_api_key.py:3
- hc/accounts/migrations/0005_auto_20160509_0801.py:3
- hc/accounts/migrations/0005_auto_20160509_0801.py:4
- hc/accounts/migrations/0005_auto_20160509_0801.py:5
- hc/accounts/migrations/0006_profile_current_team.py:3
- hc/accounts/migrations/0006_profile_current_team.py:4
- hc/accounts/migrations/0007_profile_check_limit.py:3
- hc/accounts/migrations/0008_profile_bill_to.py:3
- hc/accounts/migrations/0009_auto_20170714_1734.py:3
- hc/accounts/migrations/0010_profile_team_limit.py:3
- hc/accounts/migrations/0011_profile_sort.py:3
- hc/accounts/migrations/0012_auto_20171014_1002.py:5
- hc/accounts/migrations/0013_remove_profile_team_access_allowed.py:3
- hc/accounts/migrations/0014_auto_20171227_1530.py:3
- hc/accounts/migrations/0014_auto_20171227_1530.py:4
- hc/accounts/migrations/0014_auto_20171227_1530.py:5
- hc/accounts/migrations/0015_auto_20181029_1858.py:3
- hc/accounts/migrations/0016_remove_profile_bill_to.py:3
- hc/accounts/migrations/0017_auto_20190112_1426.py:5
- hc/accounts/migrations/0017_auto_20190112_1426.py:6
- hc/accounts/migrations/0017_auto_20190112_1426.py:7
- hc/accounts/migrations/0018_auto_20190112_1426.py:7
- hc/accounts/migrations/0018_auto_20190112_1426.py:8
- hc/accounts/migrations/0019_project_badge_key.py:3
- hc/accounts/migrations/0020_auto_20190112_1950.py:7
- hc/accounts/migrations/0020_auto_20190112_1950.py:8
- hc/accounts/migrations/0021_auto_20190112_2005.py:3
- hc/accounts/migrations/0022_auto_20190114_0857.py:3
- hc/accounts/migrations/0022_auto_20190114_0857.py:4
- hc/accounts/migrations/0023_auto_20190117_1419.py:3
- hc/accounts/migrations/0024_auto_20190119_1540.py:3
- hc/accounts/migrations/0025_remove_member_team.py:3
- hc/accounts/migrations/0026_auto_20190204_2042.py:5
- hc/accounts/migrations/0027_profile_deletion_notice_date.py:3
- hc/accounts/migrations/0028_auto_20191119_1346.py:3
- hc/accounts/migrations/0029_remove_profile_current_project.py:3
- hc/accounts/migrations/0030_member_transfer_request_date.py:3
- hc/accounts/migrations/0031_auto_20200803_1413.py:3
- hc/accounts/migrations/0032_auto_20200819_0757.py:3
- hc/accounts/migrations/0033_member_rw.py:3
- hc/accounts/migrations/0034_credential.py:5
- hc/accounts/migrations/0034_credential.py:6
- hc/accounts/migrations/0034_credential.py:7
- hc/accounts/migrations/0035_profile_reports.py:3
- hc/accounts/migrations/0036_fill_profile_reports.py:7
- hc/accounts/migrations/0036_fill_profile_reports.py:8
- hc/accounts/migrations/0037_profile_tz.py:3
- hc/accounts/migrations/0038_profile_theme.py:3
- hc/accounts/migrations/0039_remove_profile_reports_allowed.py:3
- hc/accounts/migrations/0040_auto_20210722_1244.py:3
- hc/accounts/migrations/0041_fill_role.py:7
- hc/accounts/migrations/0041_fill_role.py:8
- hc/accounts/migrations/0042_remove_member_rw.py:3
- hc/accounts/migrations/0043_add_role_manager.py:1
- hc/accounts/migrations/0044_auto_20210730_0942.py:3
- hc/accounts/migrations/0045_auto_20210908_1257.py:3
- hc/accounts/migrations/0046_profile_deletion_scheduled_date.py:3
- hc/accounts/migrations/0047_profile_over_limit_date.py:3
- hc/accounts/migrations/0048_alter_profile_user.py:3
- hc/accounts/migrations/0048_alter_profile_user.py:4
- hc/accounts/migrations/0048_alter_profile_user.py:5
- hc/accounts/migrations/0049_convert_email_lowercase.py:7
- hc/accounts/migrations/0049_convert_email_lowercase.py:8
- hc/accounts/migrations/0049_convert_email_lowercase.py:9
- hc/accounts/migrations/0049_convert_email_lowercase.py:10
- hc/accounts/migrations/0050_fix_legacy_timezones.py:4
- hc/accounts/migrations/0050_fix_legacy_timezones.py:5
- hc/accounts/migrations/0051_alter_profile_reports.py:3
- hc/accounts/migrations/0052_remove_profile_team_limit.py:3
- hc/accounts/migrations/0053_alter_profile_sms_limit.py:3
- hc/accounts/migrations/0054_profile_totp_last_timecode.py:3
- hc/accounts/migrations/0055_profile_next_report_date_idx_and_more.py:4
- hc/accounts/migrations/0055_profile_next_report_date_idx_and_more.py:5
- hc/accounts/models.py:13
- hc/accounts/models.py:14
- hc/accounts/models.py:15
- hc/accounts/models.py:16
- hc/accounts/models.py:17
- hc/accounts/models.py:18
- hc/accounts/models.py:19
- hc/accounts/models.py:20
- hc/accounts/models.py:21
- hc/accounts/models.py:22
- hc/accounts/urls.py:3
- hc/accounts/views.py:11
- hc/accounts/views.py:12
- hc/accounts/views.py:13
- hc/accounts/views.py:14
- hc/accounts/views.py:15
- hc/accounts/views.py:16
- hc/accounts/views.py:17
- hc/accounts/views.py:18
- hc/accounts/views.py:19
- hc/accounts/views.py:20
- hc/accounts/views.py:21
- hc/accounts/views.py:27
- hc/accounts/views.py:28
- hc/accounts/views.py:29
- hc/accounts/views.py:30
- hc/accounts/views.py:31
- hc/accounts/views.py:32
- hc/accounts/views.py:33
- hc/api/admin.py:9
- hc/api/admin.py:10
- hc/api/admin.py:11
- hc/api/admin.py:12
- hc/api/admin.py:13
- hc/api/admin.py:14
- hc/api/admin.py:15
- hc/api/admin.py:16
- hc/api/apps.py:7
- hc/api/apps.py:8
- hc/api/apps.py:9
- hc/api/apps.py:10
- hc/api/decorators.py:8
- hc/api/forms.py:5
- hc/api/forms.py:6
- hc/api/management/commands/pruneobjects.py:6
- hc/api/management/commands/pruneobjects.py:7
- hc/api/management/commands/prunepingsslow.py:6
- hc/api/management/commands/prunepingsslow.py:7
- hc/api/management/commands/prunetokenbucket.py:6
- hc/api/management/commands/prunetokenbucket.py:7
- hc/api/management/commands/sendalerts.py:13
- hc/api/management/commands/sendalerts.py:14
- hc/api/management/commands/sendalerts.py:15
- hc/api/management/commands/sendalerts.py:16
- hc/api/management/commands/sendreports.py:9
- hc/api/management/commands/sendreports.py:10
- hc/api/management/commands/sendreports.py:11
- hc/api/management/commands/sendreports.py:12
- hc/api/management/commands/sendreports.py:13
- hc/api/management/commands/smtpd.py:12
- hc/api/management/commands/smtpd.py:13
- hc/api/management/commands/smtpd.py:14
- hc/api/management/commands/submitchallenge.py:8
- hc/api/middleware.py:1
- hc/api/middleware.py:2
- hc/api/migrations/0001_initial.py:3
- hc/api/migrations/0001_initial.py:4
- hc/api/migrations/0002_auto_20150616_0732.py:3
- hc/api/migrations/0003_auto_20150616_1249.py:3
- hc/api/migrations/0004_auto_20150616_1319.py:6
- hc/api/migrations/0005_auto_20150630_2021.py:1
- hc/api/migrations/0005_auto_20150630_2021.py:2
- hc/api/migrations/0006_check_grace.py:3
- hc/api/migrations/0007_ping.py:1
- hc/api/migrations/0008_auto_20150801_1213.py:1
- hc/api/migrations/0009_auto_20150801_1250.py:1
- hc/api/migrations/0010_channel.py:3
- hc/api/migrations/0010_channel.py:4
- hc/api/migrations/0011_notification.py:1
- hc/api/migrations/0012_auto_20150930_1922.py:1
- hc/api/migrations/0013_auto_20151001_2029.py:1
- hc/api/migrations/0014_auto_20151019_2039.py:3
- hc/api/migrations/0015_auto_20151022_1008.py:3
- hc/api/migrations/0016_auto_20151030_1107.py:1
- hc/api/migrations/0017_auto_20151117_1032.py:1
- hc/api/migrations/0018_remove_ping_body.py:1
- hc/api/migrations/0019_check_tags.py:1
- hc/api/migrations/0020_check_n_pings.py:3
- hc/api/migrations/0021_ping_n.py:3
- hc/api/migrations/0022_auto_20160130_2042.py:3
- hc/api/migrations/0023_auto_20160131_1919.py:3
- hc/api/migrations/0024_auto_20160203_2227.py:3
- hc/api/migrations/0025_auto_20160216_1214.py:3
- hc/api/migrations/0026_auto_20160415_1824.py:3
- hc/api/migrations/0027_auto_20161213_1059.py:3
- hc/api/migrations/0028_auto_20170305_1907.py:3
- hc/api/migrations/0029_auto_20170507_1251.py:5
- hc/api/migrations/0030_check_last_ping_body.py:3
- hc/api/migrations/0031_auto_20170509_1320.py:3
- hc/api/migrations/0032_auto_20170608_1158.py:3
- hc/api/migrations/0033_auto_20170714_1715.py:3
- hc/api/migrations/0034_auto_20171227_1530.py:3
- hc/api/migrations/0035_auto_20171229_2008.py:3
- hc/api/migrations/0036_auto_20180116_2243.py:4
- hc/api/migrations/0037_auto_20180127_1215.py:3
- hc/api/migrations/0038_auto_20180318_1306.py:3
- hc/api/migrations/0039_remove_check_last_ping_body.py:3
- hc/api/migrations/0040_auto_20180517_1336.py:3
- hc/api/migrations/0041_check_desc.py:3
- hc/api/migrations/0042_auto_20181029_1522.py:3
- hc/api/migrations/0043_channel_name.py:3
- hc/api/migrations/0044_auto_20181120_2004.py:8
- hc/api/migrations/0044_auto_20181120_2004.py:9
- hc/api/migrations/0045_flip.py:3
- hc/api/migrations/0045_flip.py:4
- hc/api/migrations/0046_auto_20181218_1245.py:3
- hc/api/migrations/0047_auto_20181225_2315.py:5
- hc/api/migrations/0048_auto_20190102_0737.py:7
- hc/api/migrations/0048_auto_20190102_0737.py:8
- hc/api/migrations/0049_auto_20190102_0743.py:5
- hc/api/migrations/0049_auto_20190102_0743.py:6
- hc/api/migrations/0049_auto_20190102_0743.py:7
- hc/api/migrations/0050_ping_kind.py:3
- hc/api/migrations/0051_auto_20190104_0908.py:7
- hc/api/migrations/0051_auto_20190104_0908.py:8
- hc/api/migrations/0052_auto_20190104_1122.py:3
- hc/api/migrations/0053_check_subject.py:3
- hc/api/migrations/0054_auto_20190112_1427.py:3
- hc/api/migrations/0054_auto_20190112_1427.py:4
- hc/api/migrations/0055_auto_20190112_1427.py:7
- hc/api/migrations/0055_auto_20190112_1427.py:8
- hc/api/migrations/0056_auto_20190114_0857.py:3
- hc/api/migrations/0056_auto_20190114_0857.py:4
- hc/api/migrations/0057_auto_20190118_1319.py:3
- hc/api/migrations/0058_auto_20190312_1716.py:3
- hc/api/migrations/0059_auto_20190314_1744.py:3
- hc/api/migrations/0060_tokenbucket.py:3
- hc/api/migrations/0061_webhook_values.py:8
- hc/api/migrations/0061_webhook_values.py:9
- hc/api/migrations/0062_auto_20190720_1350.py:3
- hc/api/migrations/0062_auto_20190720_1350.py:4
- hc/api/migrations/0063_auto_20190903_0901.py:3
- hc/api/migrations/0064_auto_20191119_1346.py:3
- hc/api/migrations/0065_auto_20191127_1240.py:3
- hc/api/migrations/0066_channel_last_error.py:3
- hc/api/migrations/0067_last_error_values.py:7
- hc/api/migrations/0067_last_error_values.py:8
- hc/api/migrations/0068_auto_20200117_1023.py:3
- hc/api/migrations/0069_auto_20200117_1227.py:3
- hc/api/migrations/0069_auto_20200117_1227.py:4
- hc/api/migrations/0070_auto_20200411_1310.py:3
- hc/api/migrations/0071_check_manual_resume.py:3
- hc/api/migrations/0072_auto_20200701_1007.py:3
- hc/api/migrations/0072_auto_20200701_1007.py:4
- hc/api/migrations/0073_auto_20200721_1000.py:3
- hc/api/migrations/0074_auto_20200803_1411.py:3
- hc/api/migrations/0075_auto_20200805_1004.py:3
- hc/api/migrations/0076_auto_20201128_0951.py:3
- hc/api/migrations/0077_auto_20210506_0755.py:3
- hc/api/migrations/0078_sms_values.py:8
- hc/api/migrations/0078_sms_values.py:9
- hc/api/migrations/0079_auto_20210907_0918.py:3
- hc/api/migrations/0080_fill_slug.py:7
- hc/api/migrations/0080_fill_slug.py:8
- hc/api/migrations/0080_fill_slug.py:9
- hc/api/migrations/0081_channel_last_notify.py:3
- hc/api/migrations/0082_fill_last_notify.py:7
- hc/api/migrations/0082_fill_last_notify.py:8
- hc/api/migrations/0083_channel_disabled.py:3
- hc/api/migrations/0084_ping_body_raw.py:3
- hc/api/migrations/0085_ping_object_size.py:3
- hc/api/migrations/0086_remove_check_last_ping_was_fail_and_more.py:3
- hc/api/migrations/0086_remove_check_last_ping_was_fail_and_more.py:4
- hc/api/migrations/0087_check_failure_kw_check_filter_body_and_more.py:3
- hc/api/migrations/0088_fill_kw.py:7
- hc/api/migrations/0088_fill_kw.py:8
- hc/api/migrations/0088_fill_kw.py:9
- hc/api/migrations/0089_remove_check_subject_remove_check_subject_fail.py:3
- hc/api/migrations/0090_alter_check_filter_subject.py:3
- hc/api/migrations/0091_alter_check_filter_body.py:3
- hc/api/migrations/0092_alter_check_success_kw.py:3
- hc/api/migrations/0093_alter_check_failure_kw.py:3
- hc/api/migrations/0094_ping_rid_alter_channel_kind.py:3
- hc/api/migrations/0095_check_last_start_rid.py:3
- hc/api/migrations/0096_check_start_kw_alter_channel_kind.py:3
- hc/api/migrations/0097_alter_channel_kind.py:3
- hc/api/migrations/0098_channel_last_notify_duration.py:3
- hc/api/migrations/0099_alter_channel_disabled.py:3
- hc/api/migrations/0100_opsgenie_values.py:8
- hc/api/migrations/0100_opsgenie_values.py:9
- hc/api/migrations/0101_alter_channel_kind.py:3
- hc/api/migrations/0102_alter_check_kind.py:3
- hc/api/migrations/0103_check_badge_key.py:3
- hc/api/migrations/0104_fill_notification_code.py:8
- hc/api/migrations/0104_fill_notification_code.py:9
- hc/api/migrations/0105_alter_notification_code.py:5
- hc/api/migrations/0106_fix_tz_kiev_kyiv.py:7
- hc/api/migrations/0106_fix_tz_kiev_kyiv.py:8
- hc/api/migrations/0107_fix_legacy_timezones.py:7
- hc/api/migrations/0107_fix_legacy_timezones.py:8
- hc/api/migrations/0108_move_body_to_body_raw.py:7
- hc/api/migrations/0108_move_body_to_body_raw.py:8
- hc/api/migrations/0109_remove_ping_body.py:3
- hc/api/migrations/0110_delete_hipchat_pagerteam_zendesk.py:7
- hc/api/migrations/0110_delete_hipchat_pagerteam_zendesk.py:8
- hc/api/migrations/0111_alter_channel_kind.py:3
- hc/api/migrations/0112_alter_channel_kind.py:3
- hc/api/migrations/0113_alter_channel_kind.py:3
- hc/api/migrations/0114_flip_reason.py:3
- hc/api/migrations/0115_flip_api_flip_owner_created.py:3
- hc/api/migrations/0116_alter_check_badge_key.py:5
- hc/api/migrations/0117_fill_badge_key.py:6
- hc/api/migrations/0117_fill_badge_key.py:7
- hc/api/migrations/0118_alter_check_badge_key.py:5
- hc/api/migrations/0119_check_filter_default_fail_check_filter_http_body_and_more.py:3
- hc/api/migrations/0120_fix_ping_kind.py:5
- hc/api/migrations/0120_fix_ping_kind.py:6
- hc/api/migrations/0121_fix_legacy_timezones_ii.py:7
- hc/api/migrations/0121_fix_legacy_timezones_ii.py:8
- hc/api/migrations/0122_delete_msteams_linenotify.py:5
- hc/api/migrations/0122_delete_msteams_linenotify.py:6
- hc/api/migrations/0123_alter_channel_kind.py:3
- hc/api/migrations/0124_alter_flip_id.py:3
- hc/api/migrations/0125_alter_notification_id.py:3
- hc/api/models.py:17
- hc/api/models.py:18
- hc/api/models.py:19
- hc/api/models.py:20
- hc/api/models.py:21
- hc/api/models.py:22
- hc/api/models.py:23
- hc/api/models.py:24
- hc/api/models.py:25
- hc/api/models.py:26
- hc/api/models.py:27
- hc/api/transports.py:7
- hc/api/urls.py:5
- hc/api/views.py:14
- hc/api/views.py:15
- hc/api/views.py:16
- hc/api/views.py:17
- hc/api/views.py:18
- hc/api/views.py:19
- hc/api/views.py:28
- hc/api/views.py:29
- hc/api/views.py:30
- hc/api/views.py:31
- hc/api/views.py:32
- hc/api/views.py:33
- hc/front/context_processors.py:3
- hc/front/context_processors.py:4
- hc/front/decorators.py:7
- hc/front/decorators.py:8
- hc/front/forms.py:8
- hc/front/management/commands/populate_searchdb.py:6
- hc/front/management/commands/populate_searchdb.py:7
- hc/front/management/commands/pygmentize.py:5
- hc/front/management/commands/render_docs.py:7
- hc/front/management/commands/render_docs.py:8
- hc/front/templatetags/asciitable.py:3
- hc/front/templatetags/asciitable.py:4
- hc/front/templatetags/asciitable.py:5
- hc/front/templatetags/hc_extras.py:9
- hc/front/templatetags/hc_extras.py:10
- hc/front/templatetags/hc_extras.py:11
- hc/front/templatetags/hc_extras.py:12
- hc/front/templatetags/hc_extras.py:13
- hc/front/templatetags/hc_extras.py:14
- hc/front/templatetags/hc_extras.py:15
- hc/front/templatetags/linemode.py:3
- hc/front/templatetags/linemode.py:4
- hc/front/templatetags/linemode.py:5
- hc/front/urls.py:3
- hc/front/validators.py:7
- hc/front/validators.py:8
- hc/front/views.py:19
- hc/front/views.py:20
- hc/front/views.py:21
- hc/front/views.py:22
- hc/front/views.py:23
- hc/front/views.py:24
- hc/front/views.py:25
- hc/front/views.py:33
- hc/front/views.py:34
- hc/front/views.py:35
- hc/front/views.py:36
- hc/front/views.py:37
- hc/front/views.py:38
- hc/integrations/apprise/apps.py:6
- hc/integrations/apprise/apps.py:7
- hc/integrations/apprise/apps.py:8
- hc/integrations/apprise/forms.py:3
- hc/integrations/apprise/transport.py:3
- hc/integrations/apprise/urls.py:3
- hc/integrations/apprise/views.py:5
- hc/integrations/apprise/views.py:6
- hc/integrations/apprise/views.py:7
- hc/integrations/apprise/views.py:8
- hc/integrations/call/transport.py:7
- hc/integrations/call/urls.py:3
- hc/integrations/call/views.py:5
- hc/integrations/call/views.py:6
- hc/integrations/call/views.py:7
- hc/integrations/call/views.py:8
- hc/integrations/discord/urls.py:3
- hc/integrations/discord/views.py:8
- hc/integrations/discord/views.py:9
- hc/integrations/discord/views.py:10
- hc/integrations/discord/views.py:11
- hc/integrations/discord/views.py:12
- hc/integrations/email/forms.py:5
- hc/integrations/email/urls.py:3
- hc/integrations/email/views.py:5
- hc/integrations/email/views.py:6
- hc/integrations/email/views.py:7
- hc/integrations/email/views.py:8
- hc/integrations/email/views.py:9
- hc/integrations/email/views.py:10
- hc/integrations/github/client.py:5
- hc/integrations/github/forms.py:3
- hc/integrations/github/transport.py:5
- hc/integrations/github/urls.py:3
- hc/integrations/github/views.py:8
- hc/integrations/github/views.py:9
- hc/integrations/github/views.py:10
- hc/integrations/github/views.py:11
- hc/integrations/github/views.py:17
- hc/integrations/github/views.py:18
- hc/integrations/googlechat/transport.py:3
- hc/integrations/googlechat/urls.py:3
- hc/integrations/googlechat/views.py:5
- hc/integrations/googlechat/views.py:6
- hc/integrations/googlechat/views.py:7
- hc/integrations/googlechat/views.py:8
- hc/integrations/gotify/forms.py:5
- hc/integrations/gotify/urls.py:3
- hc/integrations/gotify/views.py:5
- hc/integrations/gotify/views.py:6
- hc/integrations/gotify/views.py:7
- hc/integrations/group/forms.py:5
- hc/integrations/group/urls.py:3
- hc/integrations/group/views.py:5
- hc/integrations/group/views.py:6
- hc/integrations/group/views.py:7
- hc/integrations/matrix/client.py:5
- hc/integrations/matrix/forms.py:3
- hc/integrations/matrix/transport.py:6
- hc/integrations/matrix/urls.py:3
- hc/integrations/matrix/views.py:5
- hc/integrations/matrix/views.py:6
- hc/integrations/matrix/views.py:7
- hc/integrations/matrix/views.py:8
- hc/integrations/matrix/views.py:9
- hc/integrations/mattermost/transport.py:3
- hc/integrations/mattermost/urls.py:3
- hc/integrations/mattermost/views.py:5
- hc/integrations/mattermost/views.py:6
- hc/integrations/mattermost/views.py:7
- hc/integrations/msteamsw/transport.py:3
- hc/integrations/msteamsw/transport.py:4
- hc/integrations/msteamsw/urls.py:3
- hc/integrations/msteamsw/views.py:5
- hc/integrations/msteamsw/views.py:6
- hc/integrations/msteamsw/views.py:7
- hc/integrations/ntfy/forms.py:5
- hc/integrations/ntfy/transport.py:3
- hc/integrations/ntfy/urls.py:3
- hc/integrations/ntfy/views.py:5
- hc/integrations/ntfy/views.py:6
- hc/integrations/ntfy/views.py:7
- hc/integrations/opsgenie/forms.py:3
- hc/integrations/opsgenie/transport.py:5
- hc/integrations/opsgenie/urls.py:3
- hc/integrations/opsgenie/views.py:6
- hc/integrations/opsgenie/views.py:7
- hc/integrations/opsgenie/views.py:8
- hc/integrations/pagertree/transport.py:3
- hc/integrations/pagertree/urls.py:3
- hc/integrations/pagertree/views.py:6
- hc/integrations/pagertree/views.py:7
- hc/integrations/pagertree/views.py:8
- hc/integrations/pd/forms.py:3
- hc/integrations/pd/transport.py:3
- hc/integrations/pd/urls.py:3
- hc/integrations/pd/views.py:8
- hc/integrations/pd/views.py:9
- hc/integrations/pd/views.py:10
- hc/integrations/pd/views.py:11
- hc/integrations/pd/views.py:17
- hc/integrations/po/forms.py:3
- hc/integrations/po/transport.py:6
- hc/integrations/po/urls.py:3
- hc/integrations/po/views.py:8
- hc/integrations/po/views.py:9
- hc/integrations/po/views.py:10
- hc/integrations/po/views.py:11
- hc/integrations/po/views.py:17
- hc/integrations/prometheus/urls.py:3
- hc/integrations/prometheus/views.py:7
- hc/integrations/prometheus/views.py:8
- hc/integrations/prometheus/views.py:9
- hc/integrations/prometheus/views.py:10
- hc/integrations/prometheus/views.py:16
- hc/integrations/pushbullet/transport.py:3
- hc/integrations/pushbullet/urls.py:3
- hc/integrations/pushbullet/views.py:8
- hc/integrations/pushbullet/views.py:9
- hc/integrations/pushbullet/views.py:10
- hc/integrations/pushbullet/views.py:11
- hc/integrations/pushbullet/views.py:12
- hc/integrations/rocketchat/transport.py:3
- hc/integrations/rocketchat/urls.py:3
- hc/integrations/rocketchat/views.py:5
- hc/integrations/rocketchat/views.py:6
- hc/integrations/rocketchat/views.py:7
- hc/integrations/shell/forms.py:5
- hc/integrations/shell/transport.py:6
- hc/integrations/shell/urls.py:3
- hc/integrations/shell/views.py:5
- hc/integrations/shell/views.py:6
- hc/integrations/shell/views.py:7
- hc/integrations/signal/forms.py:6
- hc/integrations/signal/transport.py:10
- hc/integrations/signal/urls.py:3
- hc/integrations/signal/views.py:7
- hc/integrations/signal/views.py:8
- hc/integrations/signal/views.py:9
- hc/integrations/signal/views.py:10
- hc/integrations/signal/views.py:11
- hc/integrations/slack/transport.py:6
- hc/integrations/slack/urls.py:3
- hc/integrations/slack/views.py:8
- hc/integrations/slack/views.py:9
- hc/integrations/slack/views.py:10
- hc/integrations/slack/views.py:11
- hc/integrations/slack/views.py:12
- hc/integrations/sms/transport.py:6
- hc/integrations/sms/urls.py:3
- hc/integrations/sms/views.py:5
- hc/integrations/sms/views.py:6
- hc/integrations/sms/views.py:7
- hc/integrations/sms/views.py:8
- hc/integrations/spike/transport.py:3
- hc/integrations/spike/urls.py:3
- hc/integrations/spike/views.py:5
- hc/integrations/spike/views.py:6
- hc/integrations/spike/views.py:7
- hc/integrations/telegram/forms.py:3
- hc/integrations/telegram/management/commands/settelegramwebhook.py:5
- hc/integrations/telegram/management/commands/settelegramwebhook.py:6
- hc/integrations/telegram/transport.py:5
- hc/integrations/telegram/urls.py:3
- hc/integrations/telegram/views.py:6
- hc/integrations/telegram/views.py:7
- hc/integrations/telegram/views.py:8
- hc/integrations/telegram/views.py:9
- hc/integrations/telegram/views.py:10
- hc/integrations/telegram/views.py:16
- hc/integrations/telegram/views.py:17
- hc/integrations/telegram/views.py:18
- hc/integrations/telegram/views.py:19
- hc/integrations/trello/forms.py:5
- hc/integrations/trello/transport.py:3
- hc/integrations/trello/urls.py:3
- hc/integrations/trello/views.py:7
- hc/integrations/trello/views.py:8
- hc/integrations/trello/views.py:9
- hc/integrations/trello/views.py:10
- hc/integrations/trello/views.py:11
- hc/integrations/victorops/transport.py:5
- hc/integrations/victorops/urls.py:3
- hc/integrations/victorops/views.py:5
- hc/integrations/victorops/views.py:6
- hc/integrations/victorops/views.py:7
- hc/integrations/webhook/forms.py:5
- hc/integrations/webhook/forms.py:6
- hc/integrations/webhook/transport.py:6
- hc/integrations/webhook/urls.py:3
- hc/integrations/webhook/views.py:6
- hc/integrations/webhook/views.py:7
- hc/integrations/webhook/views.py:8
- hc/integrations/whatsapp/apps.py:6
- hc/integrations/whatsapp/apps.py:7
- hc/integrations/whatsapp/apps.py:8
- hc/integrations/whatsapp/transport.py:7
- hc/integrations/whatsapp/urls.py:3
- hc/integrations/whatsapp/views.py:5
- hc/integrations/whatsapp/views.py:6
- hc/integrations/whatsapp/views.py:7
- hc/integrations/zulip/forms.py:5
- hc/integrations/zulip/transport.py:5
- hc/integrations/zulip/urls.py:3
- hc/integrations/zulip/views.py:5
- hc/integrations/zulip/views.py:6
- hc/integrations/zulip/views.py:7
- hc/lib/badges.py:3
- hc/lib/badges.py:4
- hc/lib/badges.py:5
- hc/lib/curl.py:13
- hc/lib/date.py:6
- hc/lib/date.py:7
- hc/lib/emails.py:10
- hc/lib/emails.py:11
- hc/lib/emails.py:12
- hc/lib/s3.py:8
- hc/lib/signing.py:5
- hc/lib/signing.py:6
- hc/lib/statsd.py:3
- hc/lib/typealias.py:5
- hc/lib/urls.py:5
- hc/lib/urls.py:6
- hc/lib/urls.py:7
- hc/logs/__init__.py:6
- hc/logs/admin.py:5
- hc/logs/admin.py:6
- hc/logs/admin.py:7
- hc/logs/admin.py:8
- hc/logs/management/commands/sendlogs.py:6
- hc/logs/management/commands/sendlogs.py:7
- hc/logs/management/commands/sendlogs.py:8
- hc/logs/migrations/0001_initial.py:3
- hc/logs/migrations/0001_initial.py:4
- hc/logs/migrations/0002_record_host.py:3
- hc/logs/models.py:5
- hc/logs/models.py:6
- hc/payments/context_processors.py:3
- hc/payments/context_processors.py:4
- hc/payments/migrations/0001_initial.py:1
- hc/payments/migrations/0001_initial.py:2
- hc/payments/migrations/0002_subscription_plan_id.py:1
- hc/payments/migrations/0003_subscription_address_id.py:3
- hc/payments/migrations/0004_subscription_send_invoices.py:3
- hc/payments/migrations/0005_subscription_plan_name.py:3
- hc/payments/migrations/0006_subscription_invoice_email.py:3
- hc/payments/migrations/0007_auto_20200727_1430.py:3
- hc/payments/migrations/0008_subscription_setup_date.py:3
- hc/payments/migrations/0009_alter_subscription_user.py:3
- hc/payments/migrations/0009_alter_subscription_user.py:4
- hc/payments/migrations/0009_alter_subscription_user.py:5
- hc/payments/models.py:3
- hc/payments/models.py:4
- hc/payments/urls.py:3
- hc/payments/views.py:5
- hc/payments/views.py:6
- hc/settings.py:18
- hc/settings.py:19
- hc/test.py:5
- hc/test.py:6
- hc/test.py:7
- hc/test.py:8
- hc/test.py:9
- hc/urls.py:5
- hc/urls.py:6
- hc/urls.py:7
- hc/wsgi.py:14

