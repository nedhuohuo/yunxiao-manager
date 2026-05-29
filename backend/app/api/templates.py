from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Template, TemplateNode
from ..schemas import TemplateIn, TemplateNodeIn, TemplateOut

router = APIRouter(prefix="/api/templates", tags=["templates"])


# 内置示例模板：演示「变量占位符 + 工作项树」的写法，供用户参考后改造。
# subject / description 里的 {xxx} 会在批量创建时被同名变量替换。
EXAMPLE_TEMPLATES: list[dict] = [
    {
        "name": "示例：新功能开发流程",
        "description": "一个需求拆成前端/后端/测试/上线四个任务，适合标准功能迭代。",
        "variables": ["feature_name", "fe_owner", "be_owner", "qa_owner"],
        "nodes": [
            {
                "subject": "[需求] {feature_name}",
                "category": "Req",
                "description": "功能需求：{feature_name}",
                "children": [
                    {
                        "subject": "{feature_name} - 前端开发",
                        "category": "Task",
                        "assigned_to": "{fe_owner}",
                    },
                    {
                        "subject": "{feature_name} - 后端开发",
                        "category": "Task",
                        "assigned_to": "{be_owner}",
                    },
                    {
                        "subject": "{feature_name} - 测试用例与回归",
                        "category": "Task",
                        "assigned_to": "{qa_owner}",
                    },
                    {
                        "subject": "{feature_name} - 联调与上线",
                        "category": "Task",
                    },
                ],
            }
        ],
    },
    {
        "name": "示例：线上缺陷修复",
        "description": "一个缺陷拆成定位、修复、回归三步，适合 Bug 处理流程。",
        "variables": ["bug_title", "owner"],
        "nodes": [
            {
                "subject": "[缺陷] {bug_title}",
                "category": "Bug",
                "assigned_to": "{owner}",
                "description": "线上问题：{bug_title}",
                "children": [
                    {"subject": "{bug_title} - 定位根因", "category": "Task",
                     "assigned_to": "{owner}"},
                    {"subject": "{bug_title} - 修复并自测", "category": "Task",
                     "assigned_to": "{owner}"},
                    {"subject": "{bug_title} - 回归验证", "category": "Task"},
                ],
            }
        ],
    },
    {
        "name": "示例：迭代规划",
        "description": "一个迭代主题下挂需求梳理、开发实现、验收复盘，适合 Sprint 排期。",
        "variables": ["sprint_name", "pm_owner"],
        "nodes": [
            {
                "subject": "[迭代] {sprint_name}",
                "category": "Topic",
                "assigned_to": "{pm_owner}",
                "children": [
                    {"subject": "{sprint_name} - 需求梳理", "category": "Req"},
                    {"subject": "{sprint_name} - 开发实现", "category": "Task"},
                    {"subject": "{sprint_name} - 验收与复盘", "category": "Task"},
                ],
            }
        ],
    },
]


def _build_nodes(
    template: Template, nodes_in: list[TemplateNodeIn], parent: TemplateNode | None
) -> None:
    for idx, n in enumerate(nodes_in):
        node = TemplateNode(
            template=template,
            parent=parent,
            order_index=idx,
            subject=n.subject,
            category=n.category,
            workitem_type_identifier=n.workitem_type_identifier,
            space_identifier=n.space_identifier,
            assigned_to=n.assigned_to,
            description=n.description,
            field_values=[fv.model_dump() for fv in n.field_values],
        )
        template.nodes.append(node)
        if n.children:
            _build_nodes(template, n.children, node)


def _serialize_node(node: TemplateNode) -> dict:
    return {
        "id": node.id,
        "subject": node.subject,
        "category": node.category,
        "workitem_type_identifier": node.workitem_type_identifier,
        "space_identifier": node.space_identifier,
        "assigned_to": node.assigned_to,
        "description": node.description,
        "field_values": node.field_values or [],
        "children": [_serialize_node(c) for c in node.children],
    }


def _serialize(template: Template) -> dict:
    return {
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "variables": template.variables or [],
        "created_at": template.created_at,
        "updated_at": template.updated_at,
        "nodes": [
            _serialize_node(n) for n in template.nodes if n.parent_id is None
        ],
    }


@router.get("", response_model=list[TemplateOut])
def list_templates(db: Session = Depends(get_db)):
    return [_serialize(t) for t in db.query(Template).all()]


@router.post("/seed-examples", response_model=list[TemplateOut])
def seed_examples(db: Session = Depends(get_db)):
    """一键写入内置示例模板（已存在同名的会跳过），返回新建的模板。"""
    created: list[Template] = []
    for ex in EXAMPLE_TEMPLATES:
        if db.query(Template).filter_by(name=ex["name"]).first():
            continue
        payload = TemplateIn(**ex)
        t = Template(
            name=payload.name,
            description=payload.description,
            variables=payload.variables,
        )
        db.add(t)
        _build_nodes(t, payload.nodes, None)
        created.append(t)
    db.commit()
    for t in created:
        db.refresh(t)
    return [_serialize(t) for t in created]


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: int, db: Session = Depends(get_db)):
    t = db.get(Template, template_id)
    if not t:
        raise HTTPException(404, "模板不存在")
    return _serialize(t)


@router.post("", response_model=TemplateOut)
def create_template(payload: TemplateIn, db: Session = Depends(get_db)):
    if db.query(Template).filter_by(name=payload.name).first():
        raise HTTPException(400, "同名模板已存在")
    t = Template(
        name=payload.name,
        description=payload.description,
        variables=payload.variables,
    )
    db.add(t)
    _build_nodes(t, payload.nodes, None)
    db.commit()
    db.refresh(t)
    return _serialize(t)


@router.put("/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: int, payload: TemplateIn, db: Session = Depends(get_db)
):
    t = db.get(Template, template_id)
    if not t:
        raise HTTPException(404, "模板不存在")
    t.name = payload.name
    t.description = payload.description
    t.variables = payload.variables
    # 重建节点树
    t.nodes.clear()
    db.flush()
    _build_nodes(t, payload.nodes, None)
    db.commit()
    db.refresh(t)
    return _serialize(t)


@router.delete("/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db)):
    t = db.get(Template, template_id)
    if not t:
        raise HTTPException(404, "模板不存在")
    db.delete(t)
    db.commit()
    return {"ok": True}
