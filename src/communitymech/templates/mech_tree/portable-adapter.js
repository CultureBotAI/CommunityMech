/* Index a standalone Mech tree snapshot using the shared browser view contract. */
function createPortableTree(data) {
  const pageSize = 50;
  const byId = new Map();
  const groups = new Map();
  const sorted = [...data.records].sort((left, right) =>
    left.label.localeCompare(right.label) || left.id.localeCompare(right.id));
  for (const record of sorted) {
    byId.set(record.id, record);
    if (!groups.has(record.group)) groups.set(record.group, {all: [], categories: new Map()});
    const group = groups.get(record.group);
    group.all.push(record);
    for (const category of record.categories) {
      if (!group.categories.has(category)) group.categories.set(category, []);
      group.categories.get(category).push(record);
    }
  }
  const compareLabels = (left, right) => left.label.localeCompare(right.label);
  const summary = Array.from(groups, ([id, group]) => ({
    id,
    label: id,
    count: group.all.length,
    children: Array.from(group.categories, ([category, members]) =>
      ({id: category, label: category, count: members.length})).sort(compareLabels),
  })).sort(compareLabels);
  return {
    title: data.title,
    groupsPartitionRecords: true,
    groups: () => summary,
    records(groupId, categoryId, page = 1) {
      const group = groups.get(groupId);
      const members = (categoryId == null ? group?.all : group?.categories.get(categoryId)) || [];
      const pages = Math.ceil(members.length / pageSize);
      const current = Math.max(1, Math.min(page, pages));
      const items = members.slice((current - 1) * pageSize, current * pageSize)
        .map(({id, label}) => ({id, label}));
      return {items, page: current, pages, total: members.length};
    },
    record(id) {
      const record = byId.get(id);
      if (!record) return null;
      const relations = (record.relations || []).map(relation => ({
        ...relation, targetLocal: byId.has(relation.target),
      }));
      return {...record, relations};
    },
  };
}
