"""Группы пользователей и участники."""

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.models.finance import Transaction
from app.models.group import Group, GroupMember, MemberRole
from app.models.user import User


async def user_group_ids(session: AsyncSession, user_id: int) -> list[int]:
    """Идентификаторы групп, где пользователь состоит."""
    rows = await session.scalars(
        select(GroupMember.group_id).where(GroupMember.user_id == user_id)
    )
    return list(rows)


async def get_group(session: AsyncSession, group_id: int, user: User) -> Group:
    """Группа доступна только её участникам."""
    group = await session.scalar(
        select(Group).where(Group.id == group_id).options(selectinload(Group.members))
    )
    if group is None:
        raise NotFoundError("Группа не найдена")
    if all(m.user_id != user.id for m in group.members):
        raise ForbiddenError("Вы не участник этой группы")
    return group


def _require_owner(group: Group, user: User) -> None:
    if group.owner_id != user.id:
        raise ForbiddenError("Действие доступно только владельцу группы")


async def create_group(session: AsyncSession, user: User, name: str) -> Group:
    group = Group(name=name, owner_id=user.id)
    group.members.append(GroupMember(user_id=user.id, role=MemberRole.owner))
    session.add(group)
    await session.commit()
    return group


async def list_groups(session: AsyncSession, user: User) -> list[Group]:
    ids = await user_group_ids(session, user.id)
    rows = await session.scalars(
        select(Group)
        .where(Group.id.in_(ids))
        .options(selectinload(Group.members))
        .order_by(Group.id)
    )
    return list(rows)


async def rename_group(
    session: AsyncSession, group_id: int, user: User, name: str
) -> Group:
    group = await get_group(session, group_id, user)
    _require_owner(group, user)
    group.name = name
    await session.commit()
    return group


async def delete_group(session: AsyncSession, group_id: int, user: User) -> None:
    group = await get_group(session, group_id, user)
    _require_owner(group, user)
    await session.delete(group)
    await session.commit()


async def add_member(
    session: AsyncSession, group_id: int, user: User, login: str
) -> Group:
    group = await get_group(session, group_id, user)
    _require_owner(group, user)
    target = await session.scalar(select(User).where(User.login == login.lower()))
    if target is None:
        raise NotFoundError("Пользователь с таким логином не найден")
    if any(m.user_id == target.id for m in group.members):
        raise ConflictError("Пользователь уже в группе")
    group.members.append(GroupMember(user_id=target.id))
    await session.commit()
    return group


async def remove_member(
    session: AsyncSession, group_id: int, user: User, member_id: int
) -> Group:
    """Владелец убирает любого, участник может выйти сам; владельца убрать нельзя."""
    group = await get_group(session, group_id, user)
    if member_id != user.id:
        _require_owner(group, user)
    member = next((m for m in group.members if m.user_id == member_id), None)
    if member is None:
        raise NotFoundError("Участник не найден")
    if member.role == MemberRole.owner:
        raise ConflictError("Владельца нельзя убрать, удалите группу")
    # Ушедший участник забирает свои транзакции из группы
    await session.execute(
        update(Transaction)
        .where(Transaction.group_id == group_id, Transaction.user_id == member_id)
        .values(group_id=None)
    )
    await session.delete(member)
    await session.commit()
    await session.refresh(group, ["members"])
    return group
