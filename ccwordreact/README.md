# CCWordReact

CCWordReact runs custom commands when configured users say matching words.

## Excluding channels from monitoring

Use the following administrator commands (with your server's command prefix):

- `ccwordreactset channels add <channel>` excludes a channel or thread.
- `ccwordreactset channels remove <channel>` removes an exclusion.
- `ccwordreactset channels list` lists the exclusions.
- `ccwordreactset channels clear` removes all exclusions.

Excluding a channel also excludes its threads, including forum posts. An individually excluded thread remains excluded until it is removed or the list is cleared, even if its parent is removed. Exclusions apply only to incoming messages that could trigger a custom command; they do not prevent output from being routed to an excluded channel. By default, no channels are excluded.
