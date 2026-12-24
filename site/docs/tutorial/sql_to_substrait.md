# SQL to Substrait tutorial

This is an introductory tutorial to learn the basics of Substrait for readers
already familiar with SQL. We will look at how to construct a Substrait plan
from an example query.

We'll present the plan in Protobuf text format to make it readable to newcomers.
Substrait is typically exchanged as a binary Protobuf message, but a text
representation is useful for debugging and tests. Every Protobuf excerpt below
comes from the same [complete plan](#plans).

!!! note
    In Protobuf text format, braces enclose nested messages and repeated fields
    can appear multiple times. The excerpts sometimes omit enclosing messages
    to focus on the fields being discussed.

Substrait is designed to communicate plans (mostly logical plans). Those plans
contain types, schemas, expressions, extensions, and relations. We'll look at
them in that order, going from simplest to most complex until we can construct
full plans.

![](substrait_components.svg)

This tutorial won't cover all the details of each piece, but it will give you an
idea of how they connect together. For a detailed reference of each individual
field, the best place to look is reading the
[protobuf definitions](https://github.com/substrait-io/substrait/tree/main/proto/substrait).
They represent the source-of-truth of the spec and are well-commented to address
ambiguities.

## Problem Set up

To learn Substrait, we'll build up to a specific query. We'll be using the
tables:

```sql
CREATE TABLE orders (
  product_id: i64 NOT NULL,
  quantity: i32 NOT NULL,
  order_date: date NOT NULL,
  price: decimal(10, 2)
);
```

```sql
CREATE TABLE products (
  product_id: i64 NOT NULL,
  categories: list<string NOT NULL> NOT NULL,
  details: struct<manufacturer: string, year_created: int32>,
  product_name: string
);
```

This `orders` table represents events where products were sold, recording how
many (`quantity`) and at what price (`price`). The `products` table provides
details for each product, with `product_id` as the primary key.

And we'll try to create the query:

```sql
SELECT
  product_name,
  orders.product_id,
  sum(quantity * price) as sales
FROM
  orders
INNER JOIN
  products
ON
  orders.product_id = products.product_id
WHERE
  -- categories does not contain "Computers"
  INDEX_IN('Computers', categories) IS NULL
GROUP BY
  orders.product_id,
  product_name
```

The query asks the question: For products that aren't in the `"Computers"`
category, how much has each product generated in sales?

However, Substrait doesn't correspond to SQL as much as it does to logical plans.
So to be less ambiguous, the plan we are aiming for looks like:

```
|-+ Aggregate({sales = sum(quantity * price)}, group_by=(product_id, product_name))
  |-+ InnerJoin(on=orders.product_id = products.product_id)
    |- ReadTable(orders)
    |-+ Filter(INDEX_IN("Computers", categories) IS NULL)
      |- ReadTable(products)
```

## Types and Schemas

As part of the Substrait plan, we'll need to embed the data types of the input
tables. In Substrait, each type is a distinct message, which at a minimum
contains a field for nullability. For example, a string field looks like:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:string-type"
```

Nullability is an enum not a boolean, since Substrait allows
`NULLABILITY_UNSPECIFIED` as an option, in addition to `NULLABILITY_NULLABLE`
(nullable) and `NULLABILITY_REQUIRED` (not nullable).

Other types such as `VarChar` and `Decimal` have other parameters. For example,
our `orders.price` column will be represented as:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:decimal-type"
```

Finally, there are nested compound types such as structs and list types that
have other types as parameters. For example, the `products.categories` column
is a list of strings, so can be represented as:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:list-type"
```

To know what parameters each type can take, refer to the Protobuf definitions in
[type.proto](https://github.com/substrait-io/substrait/blob/main/proto/substrait/type.proto).

Schemas of tables can be represented with a `NamedStruct` message, which is the
combination of a struct type containing all the columns and a list of column
names. For the `orders` table, this will look like:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:orders-schema"
```

Here, `names` is the names of all fields. In nested schemas, this includes the
names of subfields in depth-first order. So for the `products` table, the
`details` struct field will be included as well as the two subfields (`manufacturer`
and `year_created`) right after. And because it's depth first, these subfields
appear before `product_name`. The full schema looks like:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:products-schema"
```

## Expressions

The next basic building block we will need is expressions. Expressions can be
one of several things, including:

 * Field references
 * Literal values
 * Functions
 * Subqueries
 * Window Functions

Since some expressions such as functions can contain other expressions,
expressions can be represented as a tree. Literal values and field references
typically are the leaf nodes.

For the expression `INDEX_IN("Computers", categories) IS NULL`, we have a
field reference `categories`, a literal string `"Computers"`, and two functions---
`INDEX_IN` and `IS NULL`.

![](expression_trees.svg)

The field reference for `categories` is represented by:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:categories-reference"
```

Whereas SQL references field by names, Substrait always references fields
numerically. This means that a Substrait expression only makes sense relative
to a certain schema. As we'll see later when we discuss relations, for a filter
relation this will be relative to the input schema, so the `1` here is referring
to the second field of `products`.

!!! note
    Protobuf may not serialize fields with integer type and value 0, since 0 is the default.
    So `struct_field {}` is equivalent to `struct_field { field: 0 }`.

`"Computers"` will be translated to a literal expression:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:computer-literal"
```

Both `IS NULL` and `INDEX_IN` will be scalar function expressions. Available
functions in Substrait are defined in extension YAML files contained in
https://github.com/substrait-io/substrait/tree/main/extensions. Additional
extensions may be created elsewhere. `IS NULL` is defined as a `is_null` function
in
[functions_comparison.yaml](https://github.com/substrait-io/substrait/blob/main/extensions/functions_comparison.yaml#:~:text=%2D-,name%3A%20%22is_null%22,-description%3A%20Whether)
and `INDEX_IN` is defined as `index_in` function in
[functions_set.yaml](https://github.com/substrait-io/substrait/blob/main/extensions/functions_set.yaml#:~:text=%2D-,name%3A%20%22index_in%22,-description%3A%20%3E).

First, the expression for `INDEX_IN("Computers", categories)` is:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:index-in"
```

`function_reference` will be explained later in the plans section. For now,
understand that it's an ID that corresponds to an entry in a list of function
definitions that we will create later.

`output_type` defines the type the function outputs. We know this is a nullable
`i64` type since that is what the function definition declares in the YAML file.

`arguments` defines the arguments being passed into the function, which are all
done positionally based on the function definition in the YAML file. The two
arguments will be familiar as the literal and the field reference we
constructed earlier.

To create the final expression, we just need to wrap this in another scalar
function expression for `IS NULL`.

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:filter-expression"
```

To see what other types of expressions are available and what fields they take,
see the `Expression` proto definition in
[algebra.proto](https://github.com/substrait-io/substrait/blob/main/proto/substrait/algebra.proto#:~:text=message-,Expression,-%7B).

## Relations

In most SQL engines, a logical or physical plan is represented as a tree of
nodes, such as filter, project, scan, or join. The left diagram below may be a
familiar representation of our plan, where nodes feed data into each other
moving from left to right. In Substrait, each of these nodes is a **Relation**.

![](plan_tree_versus_expression.svg)

A relation that takes another relation as input will contain (or refer to) that
relation. This is usually a field called `input`, but sometimes different names
are used in relations that take multiple inputs. For example, join relations
take two inputs, with field names `left` and `right`. The diagram above shows
how these inputs are nested within the join and aggregate relations.

For our plan, we need to define the read relations for each table, a filter
relation to exclude the `"Computers"` category from the `products` table, a
join relation to perform the inner join, and finally an aggregate relation
to compute the total sales.

The read relations are composed of a `base_schema` and a `named_table` field.
The type of read is a named table, so the `named_table` field is present with
`names` containing the list of name segments (`my_database.my_table`). Other types
of reads include virtual tables (a table of literal values embedded in the plan)
and a list of files. See [Read Definition Types](../relations/logical_relations.md#read-definition-types) for more details.
The `base_schema` contains the schema we defined earlier, while `named_table`
identifies the table. For reading the `orders` table, the relation looks like:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:orders-read"
```

Read relations are leaf nodes. Leaf nodes don't depend on any other node for data
and usually represent a source of data in our plan. Leaf nodes are then typically
used as input for other nodes that manipulate the data. For example, our filter
node will take the `products` read relation as an input.

The filter node will also take a `condition` field, which will just be the
expression we constructed earlier.

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:filter"
```

The join relation will take two inputs. In the `left` field will be the read
relation for `orders` and in the `right` field will be the filter relation
(from `products`). The `type` field is an enum that allows us to specify
we want an inner join. Finally, the `expression` field contains the expression
to use in the join. Since we haven't used the `equal()` function yet, we use
the reference number 3 here. (Again, we'll see at the end with [plans](#plans)
how these functions are resolved.) The arguments refer to fields 0 and 4, which
are indices into the combined schema formed from the left and right inputs.
We'll discuss later in [Field Indices](#field-indices) where these come from.
Both product IDs are required, so `equal` returns a required boolean. The
following excerpt shows the join condition and type:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:join-condition"
```

The final aggregation declares two `grouping_expressions`, for `product_id` and
`product_name`. A single grouping set references those expressions by their
positions in that list, `[0, 1]`. Those positions are distinct from the input
field indices, 0 and 7, used inside the expressions. Multiple grouping sets can
be used to do cube aggregations.

For `measures`, we'll need to define `sum(quantity * price) as sales`. Substrait
is stricter about data types, and quantity is an integer while price is a
decimal. We first cast `quantity` to `decimal(10, 0)`, which can represent every
`i32` value. Multiplying that by the nullable `decimal(10, 2)` price produces a
nullable `decimal(21, 2)`, and summing those products produces a nullable
`decimal(38, 2)`.
Both `sum()` and `multiply()` are functions, defined in
[functions_arithmetic_decimal.yaml](https://github.com/substrait-io/substrait/blob/main/extensions/functions_arithmetic_decimal.yaml).
However `cast()` is a special expression type in Substrait, rather than a
function.

The cast explicitly throws an exception on failure. The aggregation phase is
`AGGREGATION_PHASE_INITIAL_TO_RESULT`, since this operation computes the result
directly from input values rather than combining intermediate aggregate states.

Finally, the naming with `as sales` will be handled at the end as part of the
plan. Field references remain positional; final column names are assigned by
the root relation. The following excerpt contains the grouping definitions and
measure, with the aggregate's join input omitted:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:aggregation"
```

## Field indices

So far, we have glossed over the field indices. Now that we've built up each
of the relations, it will be a bit easier to explain them.

Throughout the plan, data always has some implicit schema, which is modified
by each relation. Often, the schema can change *within* a relation--we'll discuss
an example in the next section. Each relation has its own rules in how schemas
are modified, called the output order or emit order. For the purposes of our
query, the relevant rules are:

* For Read relations, their output schema is the schema of the table.
* For Filter relations, the output schema is the same as in the input schema.
* For Joins relations, the input schema is the concatenation of the left and then the
  right schemas. The output schema is the same.
* For Aggregate relations, the output schema is the group by fields followed by
  the measures.


!!! note
    Sometimes it can be hard to tell what the implicit schema is. For help
    determining that, consider using the substrait-validator tool, described
    in [Next Steps](#next-steps).

The diagram below shows the mapping of field indices within each relation and
how each of the field references show up in each relations properties.

![](field_indices_layout.svg)

## Column selection and emit

Before applying `emit`, the aggregate's direct output schema is:

```
0: product_id: i64 NOT NULL
1: product_name: string
2: sales: decimal(38, 2)
```

But we want `product_name` to come before `product_id` in our output. How do we
reorder those columns?

<!-- TODO: Make this example less artificial -->

You might be tempted to add a [Project relation](../relations/logical_relations.md#project-operation)
at the end. However, the project relation only adds columns; it is not
responsible for subsetting or reordering columns.

Instead, any relation can reorder or subset columns through the `emit` property.
By default, it is set to `direct`, which outputs all columns "as is". But it can
also be specified as a sequence of field indices.

For simplicity, we will add this to the final aggregate relation. We could also
add it to all relations, only selecting the fields we strictly need in later
relations. Indeed, a good optimizer would probably do that to our plan. And for
some engines, the emit property is only valid within a project relation, so in
those cases we would need to add that relation in combination with emit. But to
keep things simple, we'll reorder the columns at the end within the aggregation
relation.

For our final column order, we set the aggregate relation's `common.emit`:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:emit"
```

## Plans

Now that we've constructed our relations, we can put them into a plan. A `Plan`
combines relation trees, extension declarations, and the metadata needed to
interpret them. The function reference IDs used earlier are resolved through
declarations at this level.

The `version` field identifies the Substrait version used by the plan:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:version"
```

The `execution_behavior` field declares how often execution context variables
are evaluated. This plan evaluates them once per execution:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:execution-behavior"
```

The `relations` field contains the plan's relation trees. Our query has one
`root` entry, whose input is the aggregate relation constructed above. A plan
can also include plain `rel` entries that other trees reference.

The root relation provides the final column names for our query. The number of
names must match the number of named fields in the output type, using the same
depth-first ordering as [`NamedStruct`](../types/named_structs.md) names. The
names correspond to the column order after `emit`:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:root-names"
```

For extensions, we need to provide `extension_urns` with the URN identifiers of the
YAML files we used and `extensions` with the list of functions we used and which
extension they come from.

In our query, we used:

 * `index_in` (1), from `functions_set.yaml`,
 * `is_null` (2), from `functions_comparison.yaml`,
 * `equal` (3), from `functions_comparison.yaml`,
 * `sum` (4), from `functions_arithmetic_decimal.yaml`,
 * `multiply` (5), from `functions_arithmetic_decimal.yaml`.

So first we can create the three extension URNs:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:extension-urns"
```

Then we can create the extensions. Each declaration uses a full
[function signature](../extensions/index.md#function-signature), such as
`multiply:dec_dec`, to identify an implementation within its extension:

```protobuf
--8<-- "examples/proto-textformat/plan/tutorial_plan.textproto:extensions"
```

Once we've added our extensions, the plan is complete. The full plan is available
in [protobuf text format](https://github.com/substrait-io/substrait/blob/main/site/examples/proto-textformat/plan/tutorial_plan.textproto).


## Next steps

**Validate and introspect plans using
[substrait-validator](https://github.com/substrait-io/substrait-validator)**.
Amongst other things, this tool can show what the current schema and column
indices are at each point in the plan. Check its
[version compatibility matrix](https://github.com/substrait-io/substrait-validator#substrait-version-support)
before use. Protobuf text plans must first be converted to a supported input
format, such as binary protobuf or JSON.

<!-- TODO: Link to helpful tools as next steps.
     https://github.com/substrait-io/substrait/issues/392 -->
