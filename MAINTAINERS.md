# Project maintenance · 项目维护

The public repository owner [vannoverpx-cmyk](https://github.com/vannoverpx-cmyk) administers this repository, sets priorities and controls releases. Project commits may use the HuoShui Contributors identity. Development uses AI assistance, including Codex for implementation, test design, release checks and documentation. Repository control and release decisions remain with the owner.

## Participate

- [Discuss a workflow](https://github.com/vannoverpx-cmyk/huoshui/discussions) using made-up filenames and samples.
- [File a reproducible problem](https://github.com/vannoverpx-cmyk/huoshui/issues/new/choose) or suggest a change.
- [Report security concerns privately](https://github.com/vannoverpx-cmyk/huoshui/security/advisories/new).
- See [contributing](CONTRIBUTING.md), [the release history](CHANGELOG.md) and [the roadmap](ROADMAP.md).

## Review process

1. Prioritize potential data loss, incorrect restores and privacy problems. Request a synthetic reproduction and affected versions. Move security discussion to private reporting.
2. Reproduce against the current release. For proposed fixes, check an interrupted operation, previous snapshot readability and the expected behavior on retry.
3. Review changes to network access, dependencies, storage format and deletion separately. Check the test matrix and release artifacts. Keep issues linked to the relevant commit or release.
4. During 0.x, support the latest tagged release. Read and restore older documented vault formats in regression checks. Any incompatible format change needs a documented migration and rollback plan before release.

维护责任由公开仓库所有者承担。项目使用 Codex 辅助开发、测试和文档工作。欢迎用合成数据报告问题。涉及数据损坏时请停止写入、保留独立副本。安全问题使用私密报告。当前维护最新正式版，格式变更需说明迁移与回滚方式。
